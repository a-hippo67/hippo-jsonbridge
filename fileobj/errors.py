"""异常。扁平，好抓。 / Exceptions. Flat, easy to catch. / Exceptions. Flat, easy to catch."""


class FileObjError(Exception):
    pass


class UnknownFormat(FileObjError):
    pass


class ProbeError(FileObjError):
    pass


class BuildError(FileObjError):
    pass
