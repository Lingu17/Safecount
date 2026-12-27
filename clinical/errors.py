class ClinicalError(Exception):
    """A problem the operator can fix. The command line prints it without a traceback."""


class InputFolderError(ClinicalError):
    """The data folder is missing a file or a column."""


class LeakError(ClinicalError):
    """An original identifier was found in an output, so nothing was published."""


class QuestionError(ClinicalError):
    """The research question is malformed or names something that is not in the dataset."""
