class DomainError(Exception):
    """요청한 쪽에 메시지를 보여 줘도 안전한 오류의 기본 클래스예요."""


class NotFound(DomainError, LookupError):
    pass


class Conflict(DomainError):
    pass


class InvalidInput(DomainError, ValueError):
    pass


class Unavailable(DomainError):
    """필요한 연동이 설정되지 않았어요."""


class UpstreamFailed(DomainError):
    """설정된 연동이 실패했어요. 원인은 로그에만 남겨요."""
