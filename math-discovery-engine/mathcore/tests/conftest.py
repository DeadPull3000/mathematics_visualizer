"""
Shared test settings for mathcore.

Hypothesis profiles: ``dev`` (the default) and ``ci``, which CI selects with
HYPOTHESIS_PROFILE=ci. The ``ci`` profile is derandomised, so a red build
reproduces locally with the same profile.
"""

import os

from hypothesis import settings

from mathcore.threads import limit_threads

# The default BLAS pools can make dense linear algebra a hundred times slower on many-core machines.
limit_threads(1)

settings.register_profile("dev", max_examples=50, deadline=None)
settings.register_profile("ci", max_examples=100, deadline=None, derandomize=True, print_blob=True)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))
