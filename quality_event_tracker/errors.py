"""Rule violations (QE001, QE002) exit 1. Usage, file and parse errors exit 2."""


class QetError(Exception):
    def __init__(self, code, rec_id, message, exit_code=None):
        super().__init__(message)
        self.code = code
        self.id = rec_id or "-"
        self.message = message
        if exit_code is None:
            exit_code = 1 if code in ("QE001", "QE002") else 2
        self.exit = exit_code


def usage(message, rec_id=None):
    return QetError("QE020", rec_id, message)
