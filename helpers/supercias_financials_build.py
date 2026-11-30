"""Old entry point, kept so `python -m helpers.supercias_financials_build` still works.

The build lives in helpers/sources/supercias_financials_build.py; earlier docs,
cron jobs and the hosted servers run it by this name.
"""

from helpers.sources.supercias_financials_build import main

if __name__ == "__main__":
    main()
