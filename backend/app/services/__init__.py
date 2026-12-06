"""Service layer (decisions.md D-044): the business logic, one module per domain.

Routers only deal with HTTP (parameters, login, response models); they call these plain functions, which take
a database session and arguments and return Pydantic models from app.schemas. Services never build HTTP
responses: they raise the errors in app.services.errors, which app.core.observability turns into the usual
{"detail", "request_id"} body.
"""
