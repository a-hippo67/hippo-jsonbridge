"""异常类型。保持扁平，调用方好抓。 / Exception types. Kept flat so callers can catch easily. / Exception types. Kept flat so callers can catch easily."""


class BridgeError(Exception):
    """本库所有异常的基类。 / Base class of all exceptions in this library. / Base class of all exceptions in this library."""


class PackageError(BridgeError):
    """OPC 包结构非法（不是 zip、缺 [Content_Types].xml、关系目标缺失等）。 / Invalid OPC package structure (not a zip, missing [Content_Types].xml, missing relationship target, etc.). / Invalid OPC package structure (not a zip, missing [Content_Types].xml, missing relationship target, etc.)."""


class PartNotFound(PackageError):
    """请求的 part 不存在。 / The requested part does not exist. / The requested part does not exist."""


class UnsupportedFormat(BridgeError):
    """无法识别的文档格式。 / Unrecognized document format. / Unrecognized document format."""


class ModelError(BridgeError):
    """语义层操作失败（节点类型不匹配、必需元素缺失等）。 / Semantic-layer operation failed (node type mismatch, required element missing, etc.). / Semantic-layer operation failed (node type mismatch, required element missing, etc.)."""


class JsonSchemaError(BridgeError):
    """JSON 对象表示不符合约定结构。 / The JSON object representation does not match the agreed structure. / The JSON object representation does not match the agreed structure."""
