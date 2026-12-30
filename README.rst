Welcome to Mathics3 Core!
=========================

|PyPI Installs| |Latest Version| |Supported Python Versions| |Anaconda|

|Packaging status|


Mathics3 is an open-source Mathematica, a general-purpose CAS (Computer Algebra System).

However, this repository contains just the Mathics3 Kernel: Python
modules for WL Built-in functions, variables, core primitives,
e.g., Symbol, a parser to create Expressions, and an evaluator to
execute them.

The home page for Mathics3 is https://mathics3.org, where you will find a list of screenshots and components making up the system.

Installing
----------

Installing locally requires several dependencies and OS package dependencies.

See the `Installing Mathics3 <https://mathics-development-guide.readthedocs.io/en/latest/installing.html>`_ for instructions on installing Mathics3.

Running:
--------

Mathics3 Kernel comes with a very simple command-line program called ``mathics3``::

  $ mathics3

  Mathics3 9.0.0
  on CPython 3.13.5 (main, Jun 20 2025, 16:57:22) [GCC 13.3.0]
  using SymPy 1.13.3, mpmath 1.3.0, numpy 2.3.2, cython Not installed

  Copyright (C) 2011-2026 The Mathics3 Team.
  This program comes with ABSOLUTELY NO WARRANTY.
  This is free software, and you are welcome to redistribute it
  under certain conditions.
  See the documentation for the full license.

  Quit by evaluating Quit[] or by pressing CONTROL-D.

  In[1]:=

Type ``mathics3 --help`` for options that can be provided.

For a more featureful frontend, see `mathicsscript
<https://pypi.org/project/mathicsscript/>`_.

For a Django front-end based web front-end see `<https://pypi.org/project/Mathics3-django/>`_.

Model Context Protocol (MCP) Server
-----------------------------------

Mathics3 Core includes a built-in, zero-dependency `Model Context Protocol (MCP) <https://modelcontextprotocol.io/>`_ server called ``mathics3-mcp`` (over standard input/output JSON-RPC 2.0) so AI agents and LLM clients (such as Claude Desktop, Cursor, OpenCode, and VS Code MCP extensions) can evaluate Wolfram Language expressions and symbolic calculus directly:

.. code-block:: bash

   $ mathics3-mcp
   # or directly via Python module:
   $ python -m mathics.mcp_server

To register ``mathics3-mcp`` in an MCP client configuration (e.g., ``claude_desktop_config.json`` or ``mcp.json``):

.. code-block:: json

   {
     "mcpServers": {
       "mathics3": {
         "command": "mathics3-mcp",
         "args": []
       }
     }
   }

Exposed MCP tools:

* ``wolfram_eval`` — evaluate any Wolfram Language expression in a persistent ``MathicsSession`` (returning ``InputForm``, ``TeXForm``, and session messages).
* ``wolfram_integrate`` — compute indefinite, definite, or improper symbolic integrals (with optional arbitrary-precision numeric evaluation ``numeric_precision``).
* ``wolfram_contour_integrate`` — compute closed circular contour integrals on the Riemann sphere.
* ``wolfram_residue`` — compute Cauchy-Lagrange residues at finite complex poles or ``Infinity``.
* ``wolfram_pade_approximant`` — compute exact rational Padé approximants of degree ``[m/n]`` about ``x0``.
* ``wolfram_reset_session`` — reset the persistent Mathics3 session and clear user definitions.


Contributing
------------

Please feel encouraged to contribute to Mathics3! Create your own fork, make the desired changes, commit, and put in a pull request (PR).


License
-------

Mathics3 is released under the GNU General Public License Version 3 (GPL3).

.. _PyPI: https://pypi.org/project/Mathics/
.. |mathicsscript| image:: https://github.com/Mathics3/mathicsscript/blob/master/screenshots/mathicsscript1.gif
.. |mathicssserver| image:: https://mathics3.org/images/mathicsserver.png
.. |Latest Version| image:: https://badge.fury.io/py/Mathics3.svg
		 :target: https://badge.fury.io/py/Mathics3
.. |PyPI Installs| image:: https://pepy.tech/badge/Mathics3
.. |Supported Python Versions| image:: https://img.shields.io/pypi/pyversions/Mathics3.svg
.. |Packaging status| image:: https://repology.org/badge/vertical-allrepos/mathics3.svg
			    :target: https://repology.org/project/mathics3/versions
.. |Anaconda| image:: https://anaconda.org/conda-forge/mathics3/badges/version.svg
