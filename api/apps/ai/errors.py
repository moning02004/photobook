class AIError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 한 줄 이유"""


class AIBadAnswer(AIError):
    """서버는 답했는데 JSON 으로 읽지 못함 (잘렸거나 글로 답함) — 작게 나눠 다시 물으면 되는 경우가 많다"""
