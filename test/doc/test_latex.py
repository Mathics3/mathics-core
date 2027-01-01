"""
Pytests for the documentation system. Basic functions and classes.
"""

import pytest

from mathics.core.load_builtin import import_and_load_builtins
from mathics.doc.latex_doc import (
    LaTeXDocChapter,
    LaTeXDocPart,
    LaTeXDocSection,
    LaTeXDocTest,
    LaTeXDocTests,
    LaTeXDocText,
    LaTeXDocumentationEntry,
    LaTeXMathicsDocumentation,
    escape_latex,
)

# Load the documentation once.
import_and_load_builtins()
LATEX_DOCUMENTATION = LaTeXMathicsDocumentation()

TEST_DOC_DATA_DICT = {
    (
        "Manual",
        "Further Tutorial Examples",
        "Curve Sketching",
        0,
    ): {
        "query": "f[x_] := 4 x / (x ^ 2 + 3 x + 5)",
        "results": [
            {
                "out": [],
                "result": "o",
            }
        ],
    },
}


@pytest.mark.skip(
    reason="1-Manual.mdoc is not here anymore. Move this test to Mathics3/Mathics-Documentation-LaTeX, or add a moke 1-Manual.doc in some place here."
)
def test_load_latex_documentation():
    """
    Test the structure of the LaTeX Documentation
    """

    documentation = LATEX_DOCUMENTATION
    doc_data = TEST_DOC_DATA_DICT

    part = documentation.get_part("manual")
    assert isinstance(
        part, LaTeXDocPart
    ), f"part must be a LaTeXDocPart. Got {type(part)}."

    assert len(part.chapters) > 2, "We should have at least 3 Chapters"

    # The first chapters don't have tests, so we start with the 3rd one.
    # Where we start is kind of arbitrary as long as we start
    # somewhere after the introductory material.

    third_chapter = part.chapters[2]
    assert isinstance(third_chapter, LaTeXDocChapter)

    first_section = third_chapter.sections[0]
    assert isinstance(first_section, LaTeXDocSection)

    doc_in_section = first_section.doc
    assert isinstance(doc_in_section, LaTeXDocumentationEntry)
    assert all(
        isinstance(
            item,
            (
                LaTeXDocText,
                LaTeXDocTests,
            ),
        )
        for item in doc_in_section.items
    )

    tests = doc_in_section.get_tests()
    assert isinstance(tests, list)
    assert isinstance(tests[0], LaTeXDocTest)

    # Check that a test has \chapter and \section marks in it and contains a LaTeX %% Test commment.
    assert (
        tests[0].latex(doc_data).startswith("%% Test")
    ), "Test LaTeX doc_data should start with '%% Test'"
    assert (
        third_chapter.latex(doc_data).index("\\chapter{") > 0
    ), "a chapter should have \\chapter in it"
    assert (
        first_section.latex(doc_data).index("\\section{") > 0
    ), "a section should have \\section in it"


@pytest.mark.skip(
    reason="1-Manual.mdoc is not here anymore. Move this test to Mathics3/Mathics-Documentation-LaTeX, or add a moke 1-Manual.doc in some place here."
)
def test_chapter():
    documentation = LATEX_DOCUMENTATION
    part = documentation.parts[1]
    chapter = part.chapters_by_slug["testing-expressions"]
    print(chapter.sections_by_slug.keys())
    section = chapter.sections_by_slug["numerical-properties"]
    expected_latex_section_head = (
        "\\section{Numerical Properties}\n"
        "\\label{reference-of-built-in-symbols/testing-expressions/numerical-properties}\n"
        "\\sectionstart\n\n\n\n"
        "\\subsection{CoprimeQ}\\index{CoprimeQ}"
    )
    latex_section_head = section.latex({}).strip()[: len(expected_latex_section_head)]

    assert latex_section_head == expected_latex_section_head
    print(60 * "@")
    latex_chapter = chapter.latex({}, quiet=False)

    count = 0
    next_pos = 0
    while True:
        print(next_pos)
        next_pos = latex_chapter.find(latex_section_head, next_pos + 64)
        if next_pos == -1:
            break
        count += 1

    assert count == 1, "The section is rendered twice"


def test_subsection_markup():
    """
    Check that <subsection> tags are converted into LaTeX subsections.
    """
    assert (
        escape_latex('Some text.\n\n<subsection title="Complex Numbers">\nMore "text".')
        == "Some text.\n\n\n\\subsection{Complex Numbers}\n\nMore ``text''."
    )
    assert escape_latex("</subsection>") == ""

    part = LATEX_DOCUMENTATION.get_part("manual")
    latex_part = part.latex({}, quiet=True)
    assert "\\subsection{Errors in Sums and Products}" in latex_part
    assert "<subsection" not in latex_part
    assert "</subsection>" not in latex_part
