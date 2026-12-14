# 0001: One application image

Status: Accepted

Build React with Node and serve its output from FastAPI alongside `/api`.
Use one non-root runtime image for web and migrations. This keeps frontend,
backend and schema code at one revision and avoids cross-origin setup.
API and missing asset paths must return 404 rather than the SPA fallback.
The template remains a plain copyable repository with fixed internal package
and port conventions; a generator, shared framework and authentication are deferred.
