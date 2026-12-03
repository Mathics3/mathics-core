"""
Objects that represent the `Definition` associated with a `Symbol` and
groups of `Definitions`.
"""

import base64
import bisect
import os
import os.path as osp
import pickle
import re
from collections import defaultdict
from collections.abc import Hashable, Iterable, Sequence
from itertools import chain, islice, pairwise
from typing import Optional

from mathics_scanner.tokeniser import full_names_pattern

from mathics.core.atoms import Integer, String
from mathics.core.attributes import A_NO_ATTRIBUTES
from mathics.core.convert.expression import to_mathics_list
from mathics.core.element import BaseElement, fully_qualified_symbol_name
from mathics.core.pattern import BasePattern
from mathics.core.rules import BaseRule, RewriteRule
from mathics.core.symbols import Atom, Symbol, SymbolList, strip_context
from mathics.core.systemsymbols import (
    BLANK_PATTERN_HEADS,
    SymbolCondition,
    SymbolDirectedInfinity,
    SymbolHoldPattern,
    SymbolN,
    SymbolPattern,
    SymbolVerbatim,
)
from mathics.core.util import canonic_filename
from mathics.settings import ROOT_DIR

# Collections of format symbols. Here we load some basic cases.
# More symbols are populated from FormMeta classes (see `mathics.builtin.forms.base`)

# The contents of $BoxForms.
BOX_FORMS: set[Symbol] = set()

# The contents of $PrintForms.
PRINT_FORMS: set[Symbol] = set()
# PRINT_FORMS.update(BOX_FORMS)

# The contents of $OutputForms.
OUTPUT_FORMS: set[Symbol] = set()
# OUTPUT_FORMS.update(PRINT_FORMS)


# Experimental: when True, the rules of a definition are ordered by their
# specificity (see ``mathics.core.pattern.specificity`` and
# ``insert_rule_by_specificity()``) instead of by ``pattern_precedence``.
# It can be set with the environment variable MATHICS3_RULE_ORDER=specificity.
# The rules of the builtin symbols are not changed if they are loaded from the
# cache of the builtin definitions.
ORDER_BY_SPECIFICITY: bool = os.environ.get("MATHICS3_RULE_ORDER", "") == "specificity"


class Definition:
    """
    A Definition is a collection of ``Rule``s and attributes which are associated with ``Symbol``.

    The ``Rule``s are internally organized in terms of the context of application in
    ``ownvalues``, ``upvalues``,  ``downvalues``,  ``subvalues``, ``nvalues``,  ``format``, etc.
    """

    # Use slots for instance attributes.
    # In contrast to the use of slots for atoms like Complex, or Integer,
    # Benchmarking is not showing a visible improvement here. So this may be wishful thinking.
    # We may remove the below assignment if it causes a problem.
    __slots__ = (
        "_literal_index",
        "_overlap_groups",
        "_rule_tables",
        "attributes",
        "builtin",
        "changed",
        "defaultvalues",
        "downvalues",
        "formatvalues",
        "is_numeric",
        "messages",
        "name",
        "nvalues",
        "options",
        "ownvalues",
        "rule_index",
        "subvalues",
        "symbol",
        "upvalues",
    )

    def __init__(
        self,
        name,
        *,
        rules_dict: dict | None = None,
        rules: tuple = (),
        attributes: int = A_NO_ATTRIBUTES,
        builtin=None,
        is_numeric: bool = False,
    ) -> None:
        rules_dict = rules_dict or {}

        # Built lazily for rule lists that are large enough to benefit.
        self._literal_index: dict | None = None

        # Used when ORDER_BY_SPECIFICITY: for each rule list, the groups of
        # its rules that may overlap, see ``OverlapGroups``.
        self._overlap_groups: dict | None = None

        # Used when ORDER_BY_SPECIFICITY: for each rule list, the ``RuleTable``
        # used to find the rules that may apply to an expression.
        self._rule_tables: dict | None = None

        self.attributes = attributes
        self.builtin = builtin
        self.changed = 0
        self.defaultvalues = rules_dict.get("defaultvalues", [])
        self.downvalues = rules_dict.get("downvalues", [])
        self.formatvalues = rules_dict.get("formatvalues", {})
        self.is_numeric = is_numeric
        self.messages = rules_dict.get("messages", [])
        self.name = name
        self.nvalues = rules_dict.get("nvalues", [])
        self.options: dict[str, BaseElement] = rules_dict.get("options", {})
        self.ownvalues = rules_dict.get("ownvalues", [])

        # For each rule list, an index of its unconditional rules by the
        # fingerprint of their patterns, see ``insert_rule()``. It belongs to
        # the list object it was built for and is rebuilt when the list is
        # replaced.
        self.rule_index: dict[str, tuple[list, dict]] = {}

        self.subvalues = rules_dict.get("subvalues", [])
        self.symbol = Symbol(name)
        self.upvalues = rules_dict.get("upvalues", [])

        for rule in rules:
            if not self.add_rule(rule):
                print(f"{rule.pattern.expr} could not be associated with {self.name}")

    def __repr__(self) -> str:
        repr_str = (
            f"<Definition: name: {self.name},"
            f"\n ownvalues: {self.ownvalues},\n"
            f" downvalues: {self.downvalues},\n"
            f" formats: {self.formatvalues},\n"
            f" attributes: {self.attributes}>"
        )
        return repr_str

    def add_rule(self, rule: BaseRule) -> bool:
        """Add a rule to one of the Rule lists. The specific rule list is
        selected using `determine_value_role().`
        """
        rule_list_name = determine_value_role(rule.pattern.expr, self.symbol)
        if rule_list_name:
            return self.add_rule_at(rule, rule_list_name)
        return False

    def add_rule_at(self, rule: BaseRule, rule_list_name: str) -> bool:
        """
        Add `rule` to the set of rules in the field with the attribute `rule_list_name`
        """
        values = self.get_values_list(rule_list_name)
        if ORDER_BY_SPECIFICITY:
            how = insert_rule_by_specificity(
                values, rule, self._get_overlap_groups(rule_list_name, values)
            )
            self._update_rule_table(rule_list_name, values, rule, how)
            return True
        length = len(values)
        insert_rule(values, rule, self.get_rule_index(rule_list_name, values))
        self._update_literal_index(rule_list_name, values, rule, len(values) == length)
        return True

    def get_rules_for(
        self, rule_list_name: str, expression: BaseElement
    ) -> Iterable[BaseRule]:
        """
        Return, in the order they are to be tried, the rules of the list
        `rule_list_name` that may apply to `expression`. Rules whose
        left-hand side is a literal expression (stored values such as
        f[1] = a) are found through an index (see ``LiteralRuleIndex``);
        only the one that is SameQ to `expression`, if any, is returned
        among them.
        """
        values = self.get_values_list(rule_list_name)
        if len(values) < LITERAL_INDEX_MIN_RULES:
            return values
        if ORDER_BY_SPECIFICITY:
            # The literal index assumes a list ordered by pattern_precedence.
            return self._get_rule_table(rule_list_name, values).rules_for(expression)
        index = self._get_literal_index(rule_list_name, values)
        if index is None:
            return values
        return index.rules_for(expression)

    def _get_rule_table(self, rule_list_name: str, values: list[BaseRule]):
        """
        The ``RuleTable`` of `values`, the rule list `rule_list_name`, built when
        first needed or when the list was changed in a way that
        ``_update_rule_table()`` did not follow.
        """
        from mathics.core.rule_table import RuleTable

        tables = getattr(self, "_rule_tables", None)
        if tables is None:
            tables = self._rule_tables = {}
        table = tables.get(rule_list_name)
        if table is None or table.rules is not values or table.size != len(values):
            groups = self._get_overlap_groups(rule_list_name, values)
            # With the literal rules first in the list, they are tried first.
            literals_first = groups is None or groups.usable
            table = tables[rule_list_name] = RuleTable(
                values, literals_first=literals_first, copy=False
            )
        return table

    def _update_rule_table(
        self, rule_list_name: str, values: list[BaseRule], rule: BaseRule, how: str
    ) -> None:
        """
        Follow the insertion of `rule` in `values`, as told by
        ``insert_rule_by_specificity()``, in the rule table of the list, or
        discard the table if that can not be done.
        """
        tables = getattr(self, "_rule_tables", None)
        if not tables:
            return
        table = tables.get(rule_list_name)
        if table is None:
            return
        if (
            how == LITERAL_APPENDED
            and table.rules is values
            and table.size == len(values) - 1
            and table.add_literal(rule)
        ):
            return
        del tables[rule_list_name]

    def _get_overlap_groups(
        self, rule_list_name: str, values: list[BaseRule]
    ) -> Optional["OverlapGroups"]:
        """
        The ``OverlapGroups`` of `values`, the rule list `rule_list_name`,
        built when first needed or when the list was changed in another way.
        """
        cache = getattr(self, "_overlap_groups", None)
        if cache is None:
            cache = self._overlap_groups = {}
        if len(values) < LITERAL_INDEX_MIN_RULES:
            # Not worth it for a few rules, as the values of a variable.
            cache.pop(rule_list_name, None)
            return None
        groups = cache.get(rule_list_name)
        if groups is None or not groups.is_valid_for(values):
            groups = cache[rule_list_name] = OverlapGroups.build(values)
        return groups

    def _get_literal_index(
        self, rule_list_name: str, values: list[BaseRule]
    ) -> Optional["LiteralRuleIndex"]:
        """
        The literal index of `values`, the rule list `rule_list_name`,
        built when first needed. None when the list can not be indexed.
        """
        cache = self._literal_index
        if cache is None:
            cache = self._literal_index = {}

        entry = cache.get(rule_list_name)
        if entry is not None and entry[0] is values:
            return entry[1]
        index = LiteralRuleIndex.build(values)
        cache[rule_list_name] = (values, index)
        return index

    def _update_literal_index(
        self,
        rule_list_name: str,
        values: list[BaseRule],
        rule: BaseRule,
        replaced: bool,
    ) -> None:
        """
        Keep the literal index of `values` right after `rule` was inserted;
        `replaced` tells whether it took the place of an existing rule.
        """
        cache = self._literal_index
        if not cache or rule_list_name not in cache:
            return
        values_indexed, index = cache[rule_list_name]
        if values_indexed is not values or index is None:
            return
        if not (is_literal_rule(rule) and index.add(rule, replaced)):
            del cache[rule_list_name]

    def get_rule_index(self, rule_list_name: str, values: list[BaseRule]) -> dict:
        """
        Return the index of the unconditional rules in `values`, the rule
        list `rule_list_name`, by pattern fingerprint.
        """
        if not hasattr(self, "rule_index"):
            # A Definition pickled before rule_index existed.
            self.rule_index = {}
        indexed = self.rule_index.get(rule_list_name)
        if indexed is not None and indexed[0] is values:
            return indexed[1]
        index: dict[Hashable, list[BaseRule]] = {}
        for existing in values:
            if not is_conditional_rule(existing):
                index.setdefault(pattern_fingerprint(existing.pattern.expr), []).append(
                    existing
                )
        self.rule_index[rule_list_name] = (values, index)
        return index

    def get_values_list(self, rule_list_name: str) -> list[BaseRule]:
        """Return a Rule value lists"""
        assert hasattr(self, rule_list_name)
        return getattr(self, rule_list_name)

    def remove_format_rule(self, lhs: BaseElement, form: str) -> bool:
        """Remove a rule"""
        format_rule_list = self.formatvalues.get(form, [])
        for index, existing in enumerate(format_rule_list):
            if existing.pattern.expr.sameQ(lhs):
                del format_rule_list[index]
                return True
        return False

    def remove_rule(self, lhs: BaseElement) -> bool:
        """Remove a rule"""
        position = determine_value_role(lhs, self.symbol)
        if position:
            values = self.get_values_list(position)
            for index, existing in enumerate(values):
                if existing.pattern.expr.sameQ(lhs):
                    del values[index]
                    if self._literal_index is not None:
                        self._literal_index.pop(position, None)
                    overlap_groups = getattr(self, "_overlap_groups", None)
                    if overlap_groups is not None:
                        overlap_groups.pop(position, None)
                    return True
        return False

    def set_values_list(self, pos: str, rules: list[BaseRule]) -> None:
        """Set one of the value lists"""
        assert pos.isalpha()
        setattr(self, pos, rules)


class Definitions:
    """The state of one instance of the Mathics3 interpreter is stored in this object.

    The state is then stored as ``Definition`` objects of the different
    symbols defined during runtime.

    In the current implementation, the ``Definitions`` object stores
    ``Definition``s in four dictionaries:

    - builtins: stores the definitions of the ``Builtin`` symbols
    - pymathics: stores the definitions of the ``Builtin`` symbols added from pymathics
      modules.
    - user: stores the definitions created during runtime.
    - definition_cache: keeps definitions obtained by merging builtins, pymathics, and
      user definitions associated with the same symbol.

    Note: we want Rules to be serializable so that we can dump and
    restore Rules to speed up startup time.
    """

    # Do not us slots for instance attributes for now.
    # In contrast to the use of slots for atoms like Complex, or Integer,
    # Benchmarking is not showing a visible improvement here.
    # We might include the below assignment if there is some benefit.
    # __slots__ = (
    #     "_change_log",
    #     "_change_marks",
    #     "_packages",
    #     "boxforms",
    #     "builtin",
    #     "context_path",
    #     "current_context",
    #     "deferred_module_variables",
    #     "definitions_cache",
    #     "inputfile",
    #     "lookup_cache",
    #     "now",
    #     "outputforms",
    #     "printforms",
    #     "proxy",
    #     "pymathics",
    #     "timing_trace_evaluation",
    #     "trace_evaluation",
    #     "trace_show_rewrite",
    #     "user",
    # )

    def __init__(
        self,
        add_builtin: bool = False,
        builtin_filename: str | None = None,
        extension_modules: tuple = (),
    ) -> None:

        # Change tracking, see begin_change_tracking(): the value of `now`
        # when each open tracking began, and the definitions changed since
        # the outermost one began.
        self._change_log: list[Definition] = []
        self._change_marks: list[int] = []

        self._packages: list[str] = []
        self.boxforms = list(BOX_FORMS)
        self.builtin: dict[str, Definition] = {}
        self.context_path: tuple[str, ...] = (
            "System`",
            "Global`",
        )
        self.current_context = "Global`"

        # The local variables of Modules that left the decision to remove
        # them to an enclosing Module (see Module.eval).
        self.deferred_module_variables: list[str] = []

        self.definitions_cache: dict[str, Definition] = {}
        self.inputfile = ""
        self.lookup_cache: dict[str, str] = {}
        self.now = 0  # increments whenever something is updated

        self.outputforms = list(OUTPUT_FORMS)
        self.printforms = list(PRINT_FORMS)
        self.proxy: dict[str, set[str]] = defaultdict(set)
        self.pymathics: dict[str, Definition] = {}
        self.timing_trace_evaluation = False

        # TraceEvaluation uses trace_evaluation and trace_show_rewrite to
        # decide what information to show.
        self.trace_evaluation = False
        self.trace_show_rewrite = False

        self.user: dict[str, Definition] = {}

        if add_builtin:
            load_builtin_definitions(self, builtin_filename, extension_modules)

    def add_default(self, name: str, rule: BaseRule) -> None:
        """Add a DefaultValue to the Symbol `name`"""
        definition = self.get_user_definition(self.lookup_name(name))
        if definition is not None:
            definition.add_rule_at(rule, "defaultvalues")
            self.mark_changed(definition)
        self.clear_definitions_cache(name)

    def add_format(
        self, name: str, rule: BaseRule, form_names: str | list = ""
    ) -> None:
        """Add a format rule"""
        definition = self.get_user_definition(self.lookup_name(name))
        forms = form_names if isinstance(form_names, (tuple, list)) else [form_names]
        if definition is not None:
            for form in forms:
                if form not in definition.formatvalues:
                    definition.formatvalues[form] = []
                insert_rule(definition.formatvalues[form], rule)
            self.mark_changed(definition)
        self.clear_definitions_cache(name)

    def add_nvalue(self, name: str, rule: BaseRule) -> None:
        """Add a nvalue rule to the Symbol `name`"""
        definition = self.get_user_definition(self.lookup_name(name))
        if definition is not None:
            definition.add_rule_at(rule, "nvalues")
            self.mark_changed(definition)
        self.clear_definitions_cache(name)

    def add_message(self, name: str, rule: BaseRule) -> None:
        """Add a message to the Symbol `name`"""
        definition = self.get_user_definition(self.lookup_name(name))
        if definition is not None:
            definition.add_rule_at(rule, "messages")
            self.mark_changed(definition)
        self.clear_definitions_cache(name)

    def add_rule(self, name: str, rule: BaseRule, position: str | None = None) -> bool:
        """Add a rule for the Symbol `name` in the list `pos`."""
        definition = self.get_user_definition(self.lookup_name(name))
        if position is None:
            result = definition.add_rule(rule)
        else:
            result = definition.add_rule_at(rule, position)
        self.mark_changed(definition)
        self.clear_definitions_cache(name)
        return result

    def add_user_definition(self, name: str, definition: Definition) -> None:
        """Assign a definition to a symbol of name `name`"""
        assert not isinstance(name, Symbol)
        self.mark_changed(definition)
        fullname = self.lookup_name(name)
        self.user[fullname] = definition
        self.clear_cache(fullname)

    def clear_attribute(self, name: str, attribute: int) -> None:
        """Clear the attributes of the Symbol `name`"""
        definition = self.get_user_definition(self.lookup_name(name))
        if definition is not None:
            definition.attributes &= ~attribute
            self.mark_changed(definition)
        self.clear_definitions_cache(name)

    def clear_cache(self, name: str | None = None) -> None:
        """Clear the definitions cache. If `name` is provided,
        just remove the definition for `name` from the definition cache.
        """
        # The definitions cache (self.definitions_cache) caches
        # (incomplete and complete) names -> Definition(), e.g. "xy"
        # -> d and "MyContext`xy" -> d. we need to clear this cache if
        # a Definition() changes (which would happen if a Definition
        # is combined from a builtin and a user definition and some
        # content in the user definition is updated) or if the lookup
        # rules change, and we could end up at a completely different
        # Definition.

        # The lookup cache (self.lookup_cache) caches what
        # lookup_name() does. we only need to update this if some
        # change happens that might change the result lookup_name()
        # calculates. we do not need to change it if a Definition()
        # changes.

        # self.proxy keeps track of all the names we cache. if we need
        # to clear the caches for only one name, e.g.  'MySymbol',
        # then we need to be able to look up all the entries that
        # might be related to it, e.g. 'MySymbol', 'A`MySymbol',
        # 'C`A`MySymbol', and so on. proxy identifies symbols using
        # their stripped name and thus might give us symbols in other
        # contexts that are actually not affected. still, this is a
        # safe solution.

        if name is None:
            self.definitions_cache = {}
            self.lookup_cache = {}
            self.proxy = defaultdict(set)
        else:
            definitions_cache = self.definitions_cache
            lookup_cache = self.lookup_cache
            tail = strip_context(name)
            for k in self.proxy.pop(tail, []):
                definitions_cache.pop(k, None)
                lookup_cache.pop(k, None)

    def clear_definitions_cache(self, name: str) -> None:
        """
        Remove from the definition cache all the entries
        associated with a `name`
        """
        definitions_cache = self.definitions_cache
        tail = strip_context(name)
        for k in self.proxy.pop(tail, []):
            definitions_cache.pop(k, None)

    def get_current_context(self) -> str:
        """Return a string with the current context"""
        return self.current_context

    def get_context_path(self) -> tuple[str, ...]:
        """return a tuple with the context path"""
        return self.context_path

    def get_inputfile(self) -> str:
        """Return the input file"""
        return self.inputfile if hasattr(self, "inputfile") else ""

    def get_builtin_names(self) -> set:
        """Return a set of builtin symbol names"""
        return set(self.builtin)

    def get_user_names(self) -> set:
        """Return a set of user symbol names"""
        return set(self.user)

    def get_pymathics_names(self) -> set:
        """Return a set of the names of symbols defined in Mathics3 modules"""
        return set(self.pymathics)

    def get_names(self) -> set:
        """
        Return a set with the names of all the symbols
        defined in the system
        """
        return (
            self.get_builtin_names()
            | self.get_pymathics_names()
            | self.get_user_names()
        )

    def get_accessible_contexts(self) -> set:
        """Return the contexts reachable though $Context or $ContextPath."""
        accessible_ctxts = set(self.context_path)
        accessible_ctxts.add(self.current_context)
        return accessible_ctxts

    def get_attributes(self, name: str) -> int:
        """
        Return the integer representing the
        attributes of the symbol `name`

        """
        return self.get_definition(name).attributes

    def get_config_value(self, name: str, default: int | None = None) -> int | None:
        "Infinity -> None, otherwise returns integer."
        try:
            value = self.get_ownvalue(name)
        except ValueError:
            return default
        if value.get_name() == "System`Infinity" or value.has_form(
            SymbolDirectedInfinity, 1
        ):
            return None
        return int(value.to_python())  # .int_value)

    def get_defaultvalues(self, name: str) -> list[BaseRule]:
        """Return the list of defaultvalues"""
        return self.get_definition(name).defaultvalues

    def get_definition(self, name: str, only_if_exists: bool = False) -> Definition:
        """
        Return the definition associated with the Symbol `name`.
        If `only_if_exists` is `True` and the symbol does not
        have an associated `Definition`, raise a `KeyError` exception.
        Otherwise, creates a temporary definition, which is not
        stored into the `Definitions` object.

        Parameters
        ----------
        name : str
            The name of the Symbol.
        only_if_exists : bool, optional
            If True, and the symbol was not already defined, raise a KeyError
            exception. Otherwise, creates a temporary Definition for
            the symbol, but does not store it. The default is False.

        Raises
        ------
        KeyError
            Raised when `name` has no definition, and `only_if_exists`
            is `True`.

        Returns
        -------
        Definition
            A definition for the requested Symbol name.

        """
        try:
            return self.definitions_cache[name]
        except KeyError:
            pass

        original_name = name
        name = self.lookup_name(name)
        user = self.user.get(name, None)
        pymathics = self.pymathics.get(name, None)
        builtin = self.builtin.get(name, None)
        candidates = [user] if user else []
        builtin_instance = None

        if pymathics:
            builtin_instance = pymathics.builtin
            candidates.append(pymathics)
        if builtin:
            candidates.append(builtin)
            if builtin_instance is None:
                builtin_instance = builtin.builtin

        len_candidates = len(candidates)
        if len_candidates == 1:
            definition = candidates[0]
        elif len_candidates == 0:
            if only_if_exists:
                raise KeyError
            definition = Definition(name=name)
            if name[-1] != "`":
                self.user[name] = definition
        else:
            definition = merge_definitions(candidates)

        self.proxy[strip_context(original_name)].add(original_name)
        self.definitions_cache[original_name] = definition
        self.lookup_cache[original_name] = name

        return definition

    def get_downvalues(self, name: str) -> list[BaseRule]:
        """Return the list of downvalues"""
        return self.get_definition(name).downvalues

    def get_rules_for(
        self, name: str, rule_list_name: str, expression: BaseElement
    ) -> Iterable[BaseRule]:
        """
        Return the rules of the list `rule_list_name` of the Symbol `name`
        to try on `expression`, in order (see ``Definition.get_rules_for``).
        """
        return self.get_definition(name).get_rules_for(rule_list_name, expression)

    def get_formats(self, name: str, format_name="") -> list[BaseRule]:
        """
        Return a list of format rules associated with `name`.
        If `format_name` is given, look at the rules associated
        to that format.
        """
        formats = self.get_definition(name).formatvalues
        result = formats.get(format_name, []) + formats.get("", [])
        result.sort(key=lambda x: x.pattern_precedence)
        return result

    def get_history_length(self) -> int:
        """Return the length of the command history. The number will
        never be greater than $HistoryLength"""
        history_length = self.get_config_value("System`$HistoryLength", 100)
        if history_length is None or history_length > 100:
            history_length = 100
        return history_length

    def get_line_no(self) -> int:
        """Get $Line, the current input line number"""
        return self.get_config_value("System`$Line", 1) or 1

    def get_matching_names(self, pattern: str | re.Pattern) -> list[str]:
        """
        Return a list of the symbol names matching a string pattern.

        A pattern containing a context mark (of the form
        "ctx_pattern`short_pattern") matches symbols whose context and
        short name individually match the two patterns. A pattern
        without a context mark matches symbols accessible through
        $Context and $ContextPath whose short names match the pattern.

        '*' matches any sequence of symbol characters or an empty
        string. '@' matches a non-empty sequence of symbol characters
        which aren't uppercase letters. In the context pattern, both
        '*' and '@' match context marks.
        """
        if isinstance(pattern, re.Pattern):
            regex = pattern
        else:
            if re.match(full_names_pattern, pattern) is None:
                # The pattern contained characters which weren't allowed
                # in symbols and aren't valid wildcards. Hence, the
                # pattern can't match any symbols.
                return []

            # If we get here, there aren't any regexp metacharacters in
            # the pattern.

            if "`" in pattern:
                ctx_pattern, short_pattern = pattern.rsplit("`", 1)
                if ctx_pattern == "":
                    ctx_pattern = "System`"
                else:
                    ctx_pattern = (
                        (ctx_pattern + "`")
                        .replace("@", "[^A-Z`]+")
                        .replace("*", ".*")
                        .replace("$", r"\$")
                    )
            else:
                short_pattern = pattern
                # start with a group matching the accessible contexts
                ctx_pattern = "(?:{})".format(
                    "|".join(re.escape(c) for c in self.get_accessible_contexts())
                )

            short_pattern = (
                short_pattern.replace("@", "[^A-Z]+")
                .replace("*", "[^`]*")
                .replace("$", r"\$")
            )
            regex = re.compile("^" + ctx_pattern + short_pattern + "$")

        return [name for name in self.get_names() if regex.match(name)]

    def get_nvalues(self, name: str) -> list[BaseRule]:
        """Return the list of nvalues"""
        return self.get_definition(name).nvalues

    def get_options(self, name: str) -> dict:
        """Get the options associated with the Symbol `name`"""
        return self.get_definition(self.lookup_name(name)).options

    def get_ownvalue(self, name: str) -> BaseElement:
        """Get ownvalue associated with `name`"""
        symbol_name = self.lookup_name(name)
        ownvalues = self.get_definition(symbol_name).ownvalues

        for ownvalue in ownvalues:
            if not isinstance(ownvalue.pattern.expr, Symbol):
                continue
            try:
                return ownvalue.get_replace_value()
            except ValueError:
                continue
        raise ValueError
        # return None

    def get_ownvalues(self, name: str) -> list[BaseRule]:
        """Return the list of ownvalues"""
        return self.get_definition(name).ownvalues

    def get_package_names(self) -> list[str | None]:
        """Return the list of names of the packages loaded in the system."""
        try:
            packages = self.get_ownvalue("System`$Packages")
        except ValueError:
            return []

        assert packages.has_form(SymbolList, None)
        return [
            c.get_string_value()
            for c in packages.get_elements()
            if c.get_string_value() is not None
        ]
        # return sorted({name.split("`")[0] for name in self.get_names()})

    def get_subvalues(self, name: str) -> list[BaseRule]:
        """Return the list of subvalues"""
        return self.get_definition(name).subvalues

    def get_upvalues(self, name: str) -> list[BaseRule]:
        """Return the list of upvalues"""
        return self.get_definition(name).upvalues

    def get_user_definition(self, name: str, create: bool = True) -> Definition:
        """
        Return a user definition for `name`. If `create` is `False`
        and a user definition is not available, raise a KeyError exception.

        Otherwise, tries to create a definition from a definition existing
        into the space of builtin definitions.

        Parameters
        ----------
        name : str
            The name of the requested symbol.
        create : bool, optional
            If `True` and the symbol does not have a definition, create it.
            Otherwise, raise a KeyError exception. The default is True.

        Raises
        ------
        KeyError

        Returns
        -------
        Optional[Definition]
            The definition of the symbol.

        """

        assert not isinstance(name, Symbol)

        existing = self.user.get(name)
        if existing:
            return existing

        if not create:
            raise KeyError(name)
        builtin = self.builtin.get(name)
        if builtin:
            attributes = builtin.attributes
            is_numeric = builtin.is_numeric
        else:
            attributes = A_NO_ATTRIBUTES
            is_numeric = False
        self.user[name] = Definition(
            name=name,
            attributes=attributes,
            is_numeric=is_numeric,
        )
        self.clear_cache(name)
        return self.user[name]

    def get_user_definitions(self) -> str:
        """Return a string encoding all the user definitions"""
        return base64.encodebytes(pickle.dumps(self.user, protocol=2)).decode("ascii")

    def get_value(
        self, name: str, pos: str, expression: BaseElement, evaluation
    ) -> BaseElement:
        """Apply rules in `pos` over `expression` until get the value of the symbol"""
        assert isinstance(name, str)
        assert "`" in name
        rules = self.get_definition(name).get_values_list(_valuesname(pos))
        for rule in rules:
            result = rule.apply(expression, evaluation)
            if result is not None:
                return result
        raise ValueError

    def have_definition(self, name: str) -> bool:
        """Check if the Symbol `name` has an associated definition."""
        try:
            self.get_definition(name, only_if_exists=True)
        except KeyError:
            return False
        return True

    def increment_line_no(self, increment: int = 1) -> None:
        """Increment $Line, the current input line number"""
        line_number = self.get_line_no()
        if line_number is not None:
            self.set_config_value("$Line", line_number + increment)

    def is_uncertain_final_value(self, last_evaluated_time: int, symbols: set) -> bool:
        """
        Used in Evaluate_do_format() to
        determine if we should (re)evaluate an expression.

        Here, for a definitions object, we check if any symbol in the
        symbols has changed. `last_evaluated_time` indicates when the
        evaluation started. If a symbol has a time greater than
        that, then things have changed since the evaluation started
        and evaluation may lead to a different result.
        """
        for name in symbols:
            try:
                symbol = self.get_definition(name, only_if_exists=True)
            except KeyError:
                # "symbol" doesn't exist, so it was never changed.
                continue
            # Get timestamp for the most-recently changed part of the given expression.
            if symbol.changed > last_evaluated_time:
                return True

        return False

    def lookup_name(self, name: str) -> str:
        """
        Determine the full name (including context) for a symbol name.

        - If the name begins with a context mark, it's in the context
          given by $Context.
        - Otherwise, if it contains a context mark, it's already fully
          specified.
        - Otherwise, it doesn't contain a context mark: try $Context,
          then each element of $ContextPath, taking the first existing
          symbol.
        - Otherwise, it's a new symbol in $Context.
        """

        cached = self.lookup_cache.get(name, None)
        if cached is not None:
            return cached

        assert isinstance(name, str)

        # Bail out if the name we're being asked to look up is already
        # fully qualified.
        if fully_qualified_symbol_name(name):
            return name

        current_context = self.current_context

        if "`" in name:
            if name.startswith("`"):
                return current_context + name.lstrip("`")
            return name

        with_context = current_context + name
        # if not self.have_definition(with_context):
        for ctx in self.context_path:
            ctx_name = ctx + name
            if self.have_definition(ctx_name):
                return ctx_name
        return with_context

    def mark_changed(self, definition: Definition) -> None:
        """Mark a definition change"""
        marks = self._change_marks
        # While a change tracking (see begin_change_tracking) is open, log a
        # definition the first time it changes after the innermost one began.
        if marks and definition.changed <= marks[-1]:
            self._change_log.append(definition)
        self.now += 1
        definition.changed = self.now

    def begin_change_tracking(self) -> int:
        """Start recording which definitions change, until the matching
        end_change_tracking(). Trackings nest; the value returned is the
        token to pass to end_change_tracking()."""
        self._change_marks.append(self.now)
        return len(self._change_log)

    def change_tracking_open(self) -> bool:
        """Whether a change tracking (begin_change_tracking) is open."""
        return bool(self._change_marks)

    def end_change_tracking(self, token: int) -> list[Definition]:
        """Close the tracking opened by begin_change_tracking() that returned
        `token`, and return the definitions changed since it began (possibly
        with repetitions, and possibly no longer in ``self.user``)."""
        self._change_marks.pop()
        changed = self._change_log[token:]
        if not self._change_marks:
            self._change_log.clear()
        return changed

    def reset_user_definition(self, name: str) -> None:
        """Remove the user definition associated with the Symbol `name`"""
        assert not isinstance(name, Symbol)
        fullname = self.lookup_name(name)
        if fullname in self.user:
            del self.user[fullname]
        self.clear_cache(fullname)
        # TODO fix changed

    def reset_user_definitions(self) -> None:
        """Remove all the user definitions"""
        self.user = {}
        self.clear_cache()
        # TODO changed

    def set_attribute(self, name: str, attribute: int) -> None:
        """Set an attribute to the Symbol `name`"""
        definition = self.get_user_definition(self.lookup_name(name))
        if definition is not None:
            definition.attributes |= attribute
            self.mark_changed(definition)
        self.clear_definitions_cache(name)

    def set_attributes(self, name: str, attributes: int) -> None:
        """Set the attribute property for the Symbol `name`"""
        definition = self.get_user_definition(self.lookup_name(name))
        if definition is not None:
            definition.attributes = attributes
            self.mark_changed(definition)
        self.clear_definitions_cache(name)

    def set_config_value(self, name: str, new_value: int) -> None:
        """Set the (own)value of an integer variable"""
        self.set_ownvalue(name, Integer(new_value))

    def set_context_path(self, context_path: Sequence[str]) -> None:
        """Set the context path"""
        assert all(isinstance(c, str) for c in context_path)
        self.set_ownvalue(
            "System`$ContextPath",
            to_mathics_list(*context_path, elements_conversion_fn=String),
        )
        self.context_path = tuple(context_path)
        self.clear_cache()

    def set_current_context(self, context: str) -> None:
        """Set the current context"""
        assert isinstance(context, str)
        self.set_ownvalue("System`$Context", String(context))
        self.current_context = context
        self.clear_cache()

    def set_inputfile(self, path: str) -> None:
        """Set the input file to `path`"""
        self.inputfile = osp.normpath(osp.abspath(path))
        self.inputfile = canonic_filename(self.inputfile)

    def set_line_no(self, line_no: int) -> None:
        """Set $Line, the current input line number"""
        self.set_config_value("$Line", line_no)

    def set_options(self, name: str, options) -> None:
        """Set the options dict associated with the Symbol `name`"""
        definition = self.get_user_definition(self.lookup_name(name))
        if definition is not None:
            definition.options = options
            self.mark_changed(definition)
        self.clear_definitions_cache(name)

    def set_ownvalue(self, name: str, value) -> None:
        """Set an ownvalue for name"""
        symbol_name = self.lookup_name(name)
        self.add_rule(name, RewriteRule(Symbol(symbol_name), value))
        self.clear_cache(symbol_name)

    def set_values(self, name: str, values: str, rules: list[BaseRule]) -> None:
        """Set a list of rules associated with the Symbol `name`"""
        pos = _valuesname(values)
        definition = self.get_user_definition(self.lookup_name(name))
        if definition is not None:
            definition.set_values_list(pos, rules)
            self.mark_changed(definition)
        self.clear_definitions_cache(name)

    def set_user_definitions(self, definitions: str) -> None:
        """Set the user definitions encoded in a string"""
        if definitions:
            self.user = pickle.loads(base64.decodebytes(definitions.encode("ascii")))
        else:
            self.user = {}
        self.clear_cache()

    def shorten_name(self, name_with_ctx: str) -> str:
        """Remove the context of the symbol name if can be deduced."""
        if "`" not in name_with_ctx:
            return name_with_ctx

        def in_ctx(name: str, ctx: str) -> bool:
            return name.startswith(ctx) and "`" not in name[len(ctx) :]

        current_context = self.current_context
        if in_ctx(name_with_ctx, current_context):
            return name_with_ctx[len(current_context) :]
        for ctx in self.context_path:
            if in_ctx(name_with_ctx, ctx):
                return name_with_ctx[len(ctx) :]
        return name_with_ctx

    def unset(self, name: str, expr: BaseElement) -> bool:
        """Remove the rule corresponding to the expression `expr` in
        the definition of Symbol `name`"""
        # These special symbol names are stored
        # as attributes of the `Definitions` object.
        # If this grows, maybe we should split this code.
        if name == "System`$BoxForms":
            self.boxforms = list(BOX_FORMS)
            return True
        if name == "System`$PrintForms":
            self.printforms = list(PRINT_FORMS)
            return True
        if name == "System`$OutputForms":
            self.outputforms = list(OUTPUT_FORMS)
            return True

        definition = self.get_user_definition(self.lookup_name(name))
        result = definition.remove_rule(expr)
        self.mark_changed(definition)
        self.clear_definitions_cache(name)
        return result

    def unset_format(self, name: str, form: str, expr: BaseElement) -> bool:
        """Remove the rule corresponding to the expression `expr` in
        the format `form` of the Definition `name`"""
        definition = self.get_user_definition(self.lookup_name(name))
        result = definition.remove_format_rule(expr, form)
        self.mark_changed(definition)
        self.clear_definitions_cache(name)
        return result


def _valuesname(name: str) -> str:
    """'NValues' -> 'n'"""
    assert name.startswith("System`"), name
    return name[7:].lower()


# FIXME: Return an enumeration, not an Optional[str].
def determine_value_role(
    pattern: BaseElement | BasePattern, target_symbol: Symbol
) -> str | None:
    """Determine the kind of Value (DownValue, OwnValue, UpValue, etc.) is being
    referred to for `target_symbol`.

    The return value is either "downvalues", "nvalues", "ownvalues",
    "subvalues", "upvalues", or None

    The following table indicates how we decide the Value "role" from
    its context inside an expression.

    Expr kind    Target Position               Value Type / Role
    ---------    --------------                -----------------
    x            Bare symbol                   OwnValues
    f[x, y]      Head position (f)             DownValues
    f[g[x]]      Tagged argument position (g)  UpValues
    f[x][y`      Nested Head position (f)      SubValues
    N[f[x]]      Numerical evaluation context  NValues
    Format[f[x]] Formatting / Display context  FormatValue
    """
    assert isinstance(target_symbol, Symbol), "target_symbol must be a symbol"
    # If pattern is a PatternObject, use the method.
    # In Set* and when Builtin symbols are loaded,
    # a pattern object is available.
    # The reason to handle BaseElement is that
    # `Unset` uses it without compiling the pattern.
    # We could compile the pattern for that case too
    # but it would introduce some overhead.
    if isinstance(pattern, BasePattern):
        return pattern.determine_value_role(target_symbol)
    # pattern is a BaseElement
    if pattern is target_symbol:
        return "ownvalues"
    if isinstance(pattern, Atom):
        return None
    if pattern.has_form(SymbolN, 2):
        position = determine_value_role(pattern.get_elements()[0], target_symbol)
        if position in (
            None,
            "upvalues",
        ):
            return None
        return "nvalues"
    if pattern.has_form(SymbolHoldPattern, 1):
        return determine_value_role(pattern.get_elements()[0], target_symbol)
    if pattern.has_form(SymbolPattern, 2):
        return determine_value_role(pattern.get_elements()[1], target_symbol)
    if pattern.has_form(SymbolCondition, 2):
        return determine_value_role(pattern.get_elements()[0], target_symbol)
    if (
        pattern.has_form(BLANK_PATTERN_HEADS, 1)
        and target_symbol is pattern.get_elements()[0]
    ):
        return "downvalues"
    if pattern.has_form(SymbolVerbatim, 1):
        content = pattern.get_elements()[0]
        if target_symbol is content:
            return "ownvalues"
        if isinstance(content, Atom):
            return None
        if content.has_form(target_symbol, None):
            return "downvalues"
        if (
            content.has_form(SymbolN, 2)
            and content.get_elements()[0].get_symbol_definition_name()
            == target_symbol.get_name()
        ):
            return "nvalues"
        if content.get_symbol_definition_name() == target_symbol.get_name():
            return "subvalues"
        for element in content.get_elements():
            if element is target_symbol or element.has_form(target_symbol, None):
                return "upvalues"
        return None

    head = pattern.get_head()

    if head is target_symbol:
        return "downvalues"

    head_pos = determine_value_role(head, target_symbol)
    if head_pos == "ownvalues":
        return "downvalues"
    if head_pos in ("downvalues", "subvalues"):
        return "subvalues"

    for element in pattern.get_elements():
        elem_position = determine_value_role(element, target_symbol)
        if elem_position in ("ownvalues", "downvalues", "subvalues"):
            return "upvalues"
    return None


def is_conditional_rule(rule: BaseRule) -> bool:
    """
    Check if the replacement rule is a conditional replacement.
    FunctionApplyRules are always considered "conditional", while
    replacement rules are conditional if the replace attribute is
    a conditional expression.
    """
    return not hasattr(rule, "replace") or rule.replace.has_form(SymbolCondition, 2)


def pattern_fingerprint(expr: BaseElement) -> Hashable:
    """
    Return a hashable summary of `expr` such that expressions that are
    SameQ have the same fingerprint. Integers, strings and symbols are
    told apart; all other atoms, whose SameQ may be looser (e.g. Reals
    of different precision), share one fingerprint.
    """
    if isinstance(expr, Symbol):
        return expr.name
    if isinstance(expr, (Integer, String)):
        return (type(expr).__name__, expr.value)
    if isinstance(expr, Atom):
        return None
    return (
        pattern_fingerprint(expr.get_head()),
        tuple(pattern_fingerprint(element) for element in expr.get_elements()),
    )


def insert_rule(
    values: list[BaseRule], rule: BaseRule, index: dict | None = None
) -> None:
    """
    Add a new rule inside a list of values.
    Rules are sorted in a way that the first elements
    in value list have more priority in evaluation.
    If there is an existent rule in `values` with
    the same pattern than `rule`,  `rule` takes its
    place.

    Parameters
    ----------
    values : list[Rule]
        A list of rules.
    rule : Rule
        A new rule.
    index : dict, optional
        The unconditional rules of `values` by pattern fingerprint, as
        built by ``Definition.get_rule_index()``; kept up to date here.
        With it, `rule` is compared only with the rules whose patterns
        have its fingerprint. Without it, with every rule in `values`,
        which makes building a definition of n rules take O(n^2) time.

    """

    # If the rule is not conditional, and there are
    # equivalent rules which are not conditional either,
    # remove them.
    if not is_conditional_rule(rule):
        if index is None:
            for position, existing in enumerate(values):
                if is_conditional_rule(existing):
                    continue
                if existing.pattern.sameQ(rule.pattern):
                    del values[position]
                    break
        else:
            bucket = index.setdefault(pattern_fingerprint(rule.pattern.expr), [])
            for existing in list(bucket):
                if existing.pattern.sameQ(rule.pattern):
                    bucket.remove(existing)
                    found = find_rule(values, existing)
                    if found is not None:
                        del values[found]
                        break
                    # `existing` was removed from `values` some other way
                    # (e.g. by Unset); look further.
            bucket.append(rule)

    # use insort_left to guarantee that if equal rules exist, newer rules will
    # get higher precedence by being inserted before them. see DownValues[].
    bisect.insort_left(values, rule, key=lambda x: x.pattern_precedence)


def find_rule(values: list[BaseRule], rule: BaseRule) -> int | None:
    """
    Return the position of the very object `rule` in `values`, or None.
    `values` is normally sorted by ``pattern_precedence`` (``insert_rule()``
    keeps it so), and then only the rules with the precedence of `rule`
    are looked at.
    """
    precedence = rule.pattern_precedence
    try:
        start = bisect.bisect_left(
            values, precedence, key=lambda x: x.pattern_precedence
        )
        end = bisect.bisect_right(
            values, precedence, lo=start, key=lambda x: x.pattern_precedence
        )
    except TypeError:
        start, end = 0, 0
    for position in range(start, end):
        if values[position] is rule:
            return position
    # Not sorted, e.g. after DownValues[f] = {...}: look everywhere.
    for position, existing in enumerate(values):
        if existing is rule:
            return position
    return None


# What ``insert_rule_by_specificity()`` returns when the rule was a literal that
# went at the end of the literal rules, and when it was anything else.
LITERAL_APPENDED = "literal appended"
INSERTED = "inserted"


def _position_of(values: list[BaseRule], rule: BaseRule, start: int = 0) -> int | None:
    """The position of the very object `rule` in `values`, from `start` on."""
    for position in range(start, len(values)):
        if values[position] is rule:
            return position
    return None


def _compare_rules(rule: BaseRule, existing: BaseRule):
    """The specificity of the pattern of `rule` with respect to `existing`'s."""
    from mathics.core.pattern.specificity import compare_patterns, rhs_tests

    return compare_patterns(
        rule.pattern, existing.pattern, rhs_tests(rule), rhs_tests(existing)
    )


def _replaces(rule: BaseRule, existing: BaseRule) -> bool:
    """
    True if `rule` takes the place of `existing`: neither is conditional and
    they have the same pattern. As in ``insert_rule()``.
    """
    return (
        not is_conditional_rule(rule)
        and not is_conditional_rule(existing)
        and existing.pattern.sameQ(rule.pattern)
    )


class OverlapGroups:
    """
    The rules of a list, ordered by specificity (see
    ``insert_rule_by_specificity()``), in groups that make it faster to find
    the rules that a new rule has to be compared with.

    The rules that are literal (``f[1]``, possibly under ``Condition``) are
    more specific than any rule that is not, so they come first in the list.
    The literal rules are kept by literal_key, and the others by
    ``overlap_key()``: rules with different keys can not match the same
    expression, so they are not compared. The rules with key None are in
    ``catch_all``.

    This only works for a list in which all the literal rules come before the
    others. If it is not, as in a list of rules given by the user, ``usable``
    is False and ``insert_rule_by_specificity()`` compares the new rule with
    every rule.
    """

    __slots__ = (
        "values",
        "size",
        "usable",
        "n_literals",
        "literal",
        "nonliteral",
        "catch_all",
        "unconditional",
    )

    def __init__(self, values: list[BaseRule]) -> None:
        self.values = values
        self.size = len(values)
        self.usable = True
        self.n_literals = 0
        self.literal: dict = {}
        self.nonliteral: dict = {}
        self.catch_all: list = []
        # The rules that are not conditional, by pattern fingerprint, to
        # find a rule with the same pattern as a new one whatever its kind.
        self.unconditional: dict = {}

    @classmethod
    def build(cls, values: list[BaseRule]) -> "OverlapGroups":
        groups = cls(values)
        seen_nonliteral = False
        for rule in values:
            if groups._is_literal(rule):
                if seen_nonliteral:
                    groups.usable = False
                    break
                groups.n_literals += 1
            else:
                seen_nonliteral = True
            groups._add(rule)
        if not groups.usable:
            groups.literal, groups.nonliteral, groups.catch_all = {}, {}, []
            groups.unconditional = {}
        return groups

    def is_valid_for(self, values: list[BaseRule]) -> bool:
        """False if `values` is not the list as this object left it."""
        return self.values is values and self.size == len(values)

    @staticmethod
    def _is_literal(rule: BaseRule) -> bool:
        from mathics.core.pattern.specificity import is_literal_pattern

        return is_literal_pattern(rule.pattern)

    @staticmethod
    def _literal_key(rule: BaseRule) -> tuple:
        from mathics.core.pattern.specificity import strip_conditions

        core, _ = strip_conditions(rule.pattern)
        return literal_key(core.expr)

    def _add(self, rule: BaseRule) -> None:
        from mathics.core.pattern.specificity import overlap_key

        if not is_conditional_rule(rule):
            fingerprint = pattern_fingerprint(rule.pattern.expr)
            self.unconditional.setdefault(fingerprint, []).append(rule)
        if self._is_literal(rule):
            self.literal.setdefault(self._literal_key(rule), []).append(rule)
            return
        key = overlap_key(rule.pattern)
        if key is None:
            self.catch_all.append(rule)
        else:
            self.nonliteral.setdefault(key, []).append(rule)

    def _remove(self, rule: BaseRule) -> None:
        from mathics.core.pattern.specificity import overlap_key

        if not is_conditional_rule(rule):
            self._discard(
                self.unconditional.get(pattern_fingerprint(rule.pattern.expr)), rule
            )
        if self._is_literal(rule):
            bucket = self.literal.get(self._literal_key(rule), [])
        else:
            key = overlap_key(rule.pattern)
            bucket = self.catch_all if key is None else self.nonliteral.get(key, [])
        self._discard(bucket, rule)

    @staticmethod
    def _discard(bucket: Optional[list], rule: BaseRule) -> None:
        if bucket is None:
            return
        for position, existing in enumerate(bucket):
            if existing is rule:
                del bucket[position]
                return

    def insert(self, rule: BaseRule) -> str:
        """
        Insert `rule` in `self.values`, which must be usable. Returns
        LITERAL_APPENDED or INSERTED.
        """
        from mathics.core.pattern.specificity import (
            MORE_SPECIFIC,
            compatible,
            overlap_key,
            signature,
        )

        values = self.values
        pattern = rule.pattern
        is_literal = self._is_literal(rule)
        if is_literal:
            region_start, region_end = 0, self.n_literals
            candidates = self.literal.get(self._literal_key(rule), [])
        else:
            region_start, region_end = self.n_literals, len(values)
            key = overlap_key(pattern)
            if key is None:
                candidates = values[region_start:]
            else:
                candidates = self.nonliteral.get(key, []) + self.catch_all

        # A rule with the same pattern is replaced, whichever kind of pattern
        # it has (a Flat attribute may have been set in between).
        if not is_conditional_rule(rule):
            fingerprint = pattern_fingerprint(pattern.expr)
            for existing in self.unconditional.get(fingerprint, ()):
                if not existing.pattern.sameQ(pattern):
                    continue
                position = _position_of(values, existing)
                if position is None:
                    continue
                if self._is_literal(existing) == is_literal:
                    values[position] = rule
                    self._remove(existing)
                    self._add(rule)
                    return INSERTED
                del values[position]
                if not is_literal:
                    self.n_literals -= 1
                self._remove(existing)
                if is_literal:
                    region_start, region_end = 0, self.n_literals
                else:
                    region_start, region_end = self.n_literals, len(values)
                candidates = [c for c in candidates if c is not existing]
                break

        # Literal rules are never less specific than a rule that is not
        # literal, so only the rules in the same region matter.
        before = set()
        sig = signature(pattern)
        for existing in candidates:
            if not compatible(sig, signature(existing.pattern)):
                continue
            if _compare_rules(rule, existing) is MORE_SPECIFIC:
                before.add(id(existing))

        position = region_end
        if before:
            for at in range(region_start, region_end):
                if id(values[at]) in before:
                    position = at
                    break
        values.insert(position, rule)
        if is_literal:
            self.n_literals += 1
        self._add(rule)
        self.size = len(values)
        if is_literal and position == region_end:
            return LITERAL_APPENDED
        return INSERTED


def insert_rule_by_specificity(
    values: list[BaseRule], rule: BaseRule, groups: Optional[OverlapGroups] = None
) -> str:
    """
    Add a new rule inside a list of values, in the order in which they are
    tried when they are applied to an expression: by specificity.

    The rule goes just before the first rule of the list that it is more
    specific than (see ``compare_patterns()``), and at the end of the list if
    there is no such rule. So a rule that can not be compared with another
    comes after it, if it was defined later. If there is a rule that is not
    conditional with the same pattern than `rule`, that is not conditional
    either, `rule` takes its place.

    Rules that can not match the same expression are not compared.

    Parameters
    ----------
    values : list[Rule]
        A list of rules, ordered by this function.
    rule : Rule
        A new rule.
    groups : OverlapGroups, optional
        The groups of the rules of `values`, as built by
        ``Definition._get_overlap_groups()``; kept up to date here. With
        them, `rule` is compared only with the rules that it may overlap with.
        Without them, or if they can not be used, with every rule in `values`.

    Returns LITERAL_APPENDED if `rule` is a literal that went at the end of the
    literal rules of `values`, and INSERTED otherwise.
    """
    from mathics.core.pattern.specificity import (
        MORE_SPECIFIC,
        compatible,
        overlap_key,
        signature,
    )

    if groups is not None and groups.usable and groups.is_valid_for(values):
        return groups.insert(rule)

    for position, existing in enumerate(values):
        if _replaces(rule, existing):
            values[position] = rule
            if groups is not None:
                groups.usable = False
                groups.size = len(values)
            return INSERTED

    key = overlap_key(rule.pattern)
    sig = signature(rule.pattern)
    before = set()
    for position, existing in enumerate(values):
        existing_key = overlap_key(existing.pattern)
        if key is not None and existing_key is not None and key != existing_key:
            continue
        if not compatible(sig, signature(existing.pattern)):
            continue
        if _compare_rules(rule, existing) is MORE_SPECIFIC:
            before.add(id(existing))

    position = len(values)
    if before:
        for at, existing in enumerate(values):
            if id(existing) in before:
                position = at
                break
    values.insert(position, rule)
    if groups is not None:
        groups.usable = False
        groups.size = len(values)
    return INSERTED


# Rule lists shorter than this are just scanned.
LITERAL_INDEX_MIN_RULES = 8

# At most this many tokens of an expression go into its literal key.
LITERAL_KEY_LIMIT = 64


def literal_key(expr: BaseElement) -> tuple:
    """
    Return a hashable key of the structure of `expr`: its heads, lengths,
    symbols, integers and strings, in prefix order. Expressions that are
    SameQ have the same key. Other atoms (Reals, Complex, ...) count only
    as "some atom", and an expression longer than LITERAL_KEY_LIMIT tokens
    is cut; both only make different expressions share a key.
    """
    tokens: list = []
    stack = [expr]
    while stack and len(tokens) < LITERAL_KEY_LIMIT:
        element = stack.pop()
        if isinstance(element, Symbol):
            tokens.append(element.name)
        elif isinstance(element, Integer):
            tokens.append(("I", element.value))
        elif isinstance(element, String):
            tokens.append(("S", element.value))
        elif isinstance(element, Atom):
            tokens.append(None)
        else:
            elements = element.get_elements()
            tokens.append(len(elements))
            stack.extend(reversed(elements))
            stack.append(element.get_head())
    if stack:
        tokens.append("...")
    return tuple(tokens)


def _has_only_plain_atoms(expr: BaseElement) -> bool:
    """True if every atom in `expr` is a Symbol, an Integer or a String."""
    if isinstance(expr, (Symbol, Integer, String)):
        return True
    if isinstance(expr, Atom):
        return False
    return _has_only_plain_atoms(expr.get_head()) and all(
        _has_only_plain_atoms(element) for element in expr.get_elements()
    )


def is_literal_rule(rule: BaseRule) -> bool:
    """
    True for an unconditional rewrite rule whose left-hand side is a
    literal expression made of symbols, integers and strings, under a head
    that is not Orderless, Flat or OneIdentity. Such a rule applies to an
    expression exactly when the expression is SameQ to its left-hand side,
    that is, when they have the same literal_key and are SameQ.
    """
    from mathics.core.pattern.ordered import OrderedExpressionPattern

    if not isinstance(rule, RewriteRule) or rule.replace.has_form(SymbolCondition, 2):
        return False
    pattern = rule.pattern
    return (
        type(pattern) is OrderedExpressionPattern
        and getattr(pattern, "isliteral", False)
        and _has_only_plain_atoms(pattern.expr)
    )


class LiteralRuleIndex:
    """
    An index of the literal rules (see ``is_literal_rule``) of a rule list,
    by the literal_key of their left-hand sides, together with the list of
    the other rules in their order.

    Evaluation tries the rules of a list in order and applies the first one
    that matches. Of the literal rules, only one SameQ to the expression
    can match, so it is enough to try that one, at its place among the
    other rules. Its place is found from the sort keys
    (``pattern_precedence``) by which ``insert_rule`` keeps the list
    ordered. So the index is only built for a list in that order, and where
    no literal rule shares its sort key with another rule.

    The order of the literal rules among themselves does not matter, since
    at most one of them matches. The order of all the other rules,
    including those that share a sort key and so stay in the order in which
    they were assigned, is the order of the list itself.
    """

    def __init__(self, table: dict, others: list, other_keys: list):
        self.table = table
        self.others = others
        self.other_keys = other_keys
        self.other_key_set = set(other_keys)

    @classmethod
    def build(cls, values: list[BaseRule]) -> Optional["LiteralRuleIndex"]:
        """The index of `values`, or None if it can not be indexed."""
        try:
            keys = [rule.pattern_precedence for rule in values]
            if any(later < earlier for earlier, later in pairwise(keys)):
                return None
            table: dict[tuple, list[BaseRule]] = {}
            others: list[BaseRule] = []
            other_keys: list = []
            # The sort keys of the literal rules; many literal rules
            # (f[1], f[2], ...) share one. It is only checked against the
            # keys of the other rules: a literal rule whose place among them
            # the keys do not decide makes the list not indexed.
            literal_precedences = set()
            for rule, key in zip(values, keys):
                if is_literal_rule(rule):
                    table.setdefault(literal_key(rule.pattern.expr), []).append(rule)
                    literal_precedences.add(key)
                else:
                    others.append(rule)
                    other_keys.append(key)
            if not literal_precedences.isdisjoint(other_keys):
                return None
        except TypeError:
            # sort keys that do not compare or hash
            return None
        return cls(table, others, other_keys)

    def rules_for(self, expression: BaseElement) -> Iterable[BaseRule]:
        """The rules to try on `expression`, in order."""
        if not self.table:
            return self.others
        bucket = self.table.get(literal_key(expression))
        if bucket:
            for rule in bucket:
                if rule.pattern.expr.sameQ(expression):
                    position = bisect.bisect_left(
                        self.other_keys, rule.pattern_precedence
                    )
                    if position == 0:
                        return chain((rule,), self.others)
                    return chain(
                        islice(self.others, position),
                        (rule,),
                        islice(self.others, position, None),
                    )
        return self.others

    def add(self, rule: BaseRule, replaced: bool) -> bool:
        """
        Record the literal rule `rule`, just inserted in the list; if
        `replaced`, it took the place of a rule with the same left-hand
        side. Return False if the index can not follow the change and must
        be rebuilt.
        """
        try:
            if rule.pattern_precedence in self.other_key_set:
                return False
        except TypeError:
            return False
        bucket = self.table.setdefault(literal_key(rule.pattern.expr), [])
        kept = [
            existing
            for existing in bucket
            if not existing.pattern.expr.sameQ(rule.pattern.expr)
        ]
        if replaced and len(kept) == len(bucket):
            # The rule replaced was not one of the indexed ones.
            return False
        kept.append(rule)
        bucket[:] = kept
        return True


def merge_definitions(candidates: list[Definition]) -> Definition:
    """Build a Definition object by merging other definitions"""
    rules: dict = {
        key: []
        for key in (
            "ownvalues",
            "downvalues",
            "subvalues",
            "upvalues",
            "nvalues",
            "defaultvalues",
            "messages",
        )
    }
    first_candidate = candidates[0]
    name = first_candidate.name

    is_numeric = first_candidate.is_numeric
    attributes = first_candidate.attributes
    builtin_instance = candidates[-1].builtin
    formatvalues: dict[str, list[BaseRule]] = {}
    options: dict = {}
    rules["formatvalues"] = formatvalues

    for candidate in candidates:
        builtin_instance = builtin_instance or candidate.builtin
        for key, rule in rules.items():
            if isinstance(rule, list):
                rule.extend(getattr(candidate, key))

        # formats are dictionaries, and must be handled
        # differently.
        for form, format_rules in candidate.formatvalues.items():
            if form in formatvalues:
                formatvalues[form].extend(format_rules)
            else:
                formatvalues[form] = format_rules

    rules["options"] = options
    # Options are updated in reversed order.
    for candidate in candidates[::-1]:
        # This behaviour for options is different than in WMA:
        # because of this, ``Unprotect[Expand]; ClearAll[Expand]; Options[Expand]``
        # returns the builtin options of ``Expand`` instead of an empty list, like
        # in WMA.
        # To get this behavior, we could pick the options from the first
        # candidate.
        options.update(candidate.options)

    # Now, build the new definition and return it.
    return Definition(
        name=name,
        rules_dict=rules,
        attributes=attributes,
        builtin=builtin_instance,
        is_numeric=is_numeric,
    )


def load_builtin_definitions(
    self: Definitions,
    builtin_filename: str | None = None,
    extension_modules: tuple = (),
):
    """
    Load definitions from Builtin classes, autoload files, and extension modules.
    """
    from mathics.core.load_builtin import (
        definition_contribute,
        mathics3_builtins_modules,
    )
    from mathics.eval.files_io.files import get_file_time
    from mathics.eval.pymathics import load_pymathics_module
    from mathics.session import autoload_files

    loaded = False
    if builtin_filename is not None:
        builtin_dates = [
            get_file_time(module.__file__) for module in mathics3_builtins_modules
        ]
        builtin_time = max(builtin_dates)
        if get_file_time(builtin_filename) > builtin_time:
            with open(builtin_filename, "rb") as builtin_file:
                self.builtin = pickle.load(builtin_file)
            loaded = True
    if not loaded:
        definition_contribute(self)
        for module in extension_modules:
            load_pymathics_module(self, module)

        if builtin_filename is not None:
            with open(builtin_filename, "wb") as builtin_file:
                pickle.dump(self.builtin, builtin_file, -1)

    autoload_files(self, ROOT_DIR, "Autoload")
    autoload_files(self, osp.join(ROOT_DIR, "SystemFiles"), "Formats")
