"""What this package raises."""


class MarkdownError(Exception):
    """Something the caller can put right. The message is one sentence that says how."""


class SettingsError(MarkdownError):
    """A setting, an option or a plug-in's name that is wrong."""
