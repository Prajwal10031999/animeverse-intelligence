"""Error types raised by the Wikipedia client. All messages are safe to show to an MCP client."""


class WikipediaError(Exception):
    """Base class for anticipated Wikipedia failures."""

    code = "wikipedia_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class InvalidInputError(WikipediaError):
    code = "invalid_input"


class PageNotFoundError(WikipediaError):
    code = "not_found"


class UpstreamError(WikipediaError):
    code = "upstream_error"


class RateLimitedError(UpstreamError):
    code = "rate_limited"


class UpstreamTimeoutError(UpstreamError):
    code = "timeout"


class MalformedResponseError(UpstreamError):
    code = "malformed_response"
