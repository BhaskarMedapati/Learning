# #app/utils/exception_handling.py

import traceback
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException


def register_exception_handlers(app):

    # 1️⃣ VALIDATION + INVALID JSON
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):

        # Detect JSON format errors
        for err in exc.errors():
            if err.get("type") == "json_invalid":
                return JSONResponse(
                    status_code=400,
                    content={
                        "message": "Invalid JSON format - commas or comments or missing json format."
                    },
                )

        # Normal validation formatting
        errors = []
        for err in exc.errors():
            field = err["loc"][-1].replace("_", " ").capitalize()
            message = err["msg"]

            if message.lower().startswith("value error,"):
                message = message.split(",", 1)[1].strip()

            if message == "Field required":
                message = "is required."

            errors.append(f"{field} {message}")

        return JSONResponse(
            status_code=422,
            content={
                "message": "Invalid input.",
                "errors": errors
            },
        )


    # 2️⃣ GLOBAL INTERNAL ERROR
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        traceback.print_exc()

        return JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error."
            },
        )




# from fastapi import Request
# from fastapi.responses import JSONResponse
# from fastapi.exceptions import RequestValidationError
# from starlette.exceptions import HTTPException as StarletteHTTPException
# from sqlalchemy.exc import IntegrityError, OperationalError, DataError
# import traceback

    
# def register_exception_handlers(app):

#     # 1️⃣ REQUEST VALIDATION ERRORS (Schema / Missing fields / Wrong type)
#     @app.exception_handler(RequestValidationError)
#     async def validation_exception_handler(request: Request, exc: RequestValidationError):
#         return JSONResponse(
#             status_code=422,
#             content={
#                 "success": False,
#                 "error_type": "ValidationError",
#                 "message": "Input validation failed.",
#                 "errors": exc.errors(),
#             },
#         )

#     # 2️⃣ HTTP EXCEPTIONS (From your routers)
#     @app.exception_handler(StarletteHTTPException)
#     async def http_exception_handler(request: Request, exc: StarletteHTTPException):
#         return JSONResponse(
#             status_code=exc.status_code,
#             content={
#                 "success": False,
#                 "error_type": "HTTPException",
#                 "message": exc.detail,
#             },
#         )

#     # 3️⃣ DATABASE INTEGRITY ERRORS (Duplicate, FK errors, etc.)
#     @app.exception_handler(IntegrityError)
#     async def integrity_exception_handler(request: Request, exc: IntegrityError):
#         return JSONResponse(
#             status_code=400,
#             content={
#                 "success": False,
#                 "error_type": "DatabaseIntegrityError",
#                 "message": "Duplicate entry or invalid reference in database.",
#             },
#         )

#     # 4️⃣ DATABASE DATA ERRORS (Wrong datatype, overflow, etc.)
#     @app.exception_handler(DataError)
#     async def data_exception_handler(request: Request, exc: DataError):
#         return JSONResponse(
#             status_code=400,
#             content={
#                 "success": False,
#                 "error_type": "DatabaseDataError",
#                 "message": "Invalid data format for database field.",
#             },
#         )

#     # 5️⃣ DATABASE CONNECTION ERRORS
#     @app.exception_handler(OperationalError)
#     async def operational_exception_handler(request: Request, exc: OperationalError):
#         return JSONResponse(
#             status_code=500,
#             content={
#                 "success": False,
#                 "error_type": "DatabaseConnectionError",
#                 "message": "Database connection failed.",
#             },
#         )

    # # 6️⃣ GLOBAL INTERNAL SERVER ERROR (Last fallback only)
    # @app.exception_handler(Exception)
    # async def global_exception_handler(request: Request, exc: Exception):
    #     traceback.print_exc()

    #     return JSONResponse(
    #         status_code=500,
    #         content={
    #             "success": False,
    #             "error_type": "InternalServerError",
    #             "message": "An unexpected error occurred. Please contact support.",
    #         },
    #     )