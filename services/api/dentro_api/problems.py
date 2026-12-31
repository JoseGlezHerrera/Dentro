"""Answers the app can explain. It gets a code and facts, and writes the sentence in the reader's language."""

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class Problem(Exception):
    def __init__(self, status: int, code: str, **facts: object) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.facts = facts


def answer(status: int, code: str, **facts: object) -> JSONResponse:
    return JSONResponse(jsonable_encoder({"error": code, **facts}), status)


def install(app: FastAPI) -> None:
    @app.exception_handler(Problem)
    def known(_: Request, problem: Problem) -> JSONResponse:
        return answer(problem.status, problem.code, **problem.facts)

    @app.exception_handler(RequestValidationError)
    def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        # Says which field, never what was sent: it could be a key.
        return answer(422, "invalid", fields=[".".join(map(str, e["loc"][1:])) for e in error.errors()])
