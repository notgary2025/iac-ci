"""Domain errors that callers must handle explicitly."""

class ActionDisabledError(RuntimeError): pass
class BudgetUnmintableError(RuntimeError): pass
class PayloadTooLargeError(ValueError): pass
class ConfigValidationError(ValueError): pass
class AuthorizationError(PermissionError): pass
class LockHeldError(RuntimeError): pass
class EngineAckError(RuntimeError): pass
class SignerHorizonExceededError(RuntimeError): pass
class PollDeadlineExceededError(RuntimeError): pass
class TriggerMismatchError(RuntimeError): pass
class MalformedResultError(ValueError): pass
class ChecksumMismatchError(ValueError): pass
class CredentialExpiredError(RuntimeError): pass
class ConfigResolutionError(ValueError): pass
