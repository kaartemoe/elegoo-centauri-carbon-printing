"""Custom exception hierarchy for Elegoo Centauri printing scripts.

Using specific exception types instead of bare RuntimeError makes it easier
to catch and handle different failure modes (download errors vs. printer
errors vs. safety refusals) in calling code and agent integrations.
"""


class PrinterError(Exception):
    """Base exception for all Elegoo Centauri printing errors."""


class DownloadError(PrinterError):
    """Error downloading or locating a model file."""


class ValidationError(PrinterError):
    """Error validating a file (wrong type, size, corrupt archive, etc.)."""


class SafetyError(PrinterError):
    """Safety refusal (G-code download, path traversal, rejected suffix, etc.)."""


class SliceError(PrinterError):
    """Error during model slicing."""


class UploadError(PrinterError):
    """Error uploading G-code to the printer."""


class PrintCommandError(PrinterError):
    """Error sending the start-print command via WebSocket."""
