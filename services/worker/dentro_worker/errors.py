class StepError(Exception):
    """Something the person can act on. Shown without a traceback.

    `code` and `facts` travel to the API, and the app turns them into advice in the reader's language.
    """

    def __init__(self, message: str, code: str = "internal", **facts: object) -> None:
        super().__init__(message)
        self.code = code
        self.facts = facts


class Stopped(Exception):
    """The work was told to stop from outside. Finished steps are kept."""
