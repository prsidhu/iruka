"""Two versions on purpose.

__version__     the package: bumps on any release.
SCORER_VERSION  the ruler: bumps only when the same inputs could produce a different scorecard
                (a matching rule, a default constant, an error-class definition). It is part of
                the ruler digest, so two scorecards with different scorer versions never compare.
"""

__version__ = "0.1.0"
SCORER_VERSION = "1.2.0"
