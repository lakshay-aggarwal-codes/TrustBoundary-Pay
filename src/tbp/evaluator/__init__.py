"""Independent evaluator (contract section 11).

Independence rule (section 11.1): this package imports only the standard library, third-party
libraries and ``tbp.contracts`` / ``tbp.evaluator``. It never imports ``tbp.executor``,
``tbp.upstream``, ``tbp.rail`` or any other service package; ``tests/evaluator/test_independence.py``
fails the build if it does.
"""

from __future__ import annotations
