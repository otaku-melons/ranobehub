from pydantic import BaseModel

class AttributeModel(BaseModel):
	"""Attribute model."""

	id: int
	title: str
	count: int

class AttributesDataModel(BaseModel):
	"""Attributes data model."""

	tags: tuple[AttributeModel, ...]
	events: tuple[AttributeModel, ...]

class AttributesRootModel(BaseModel):
	"""Attributes root model."""

	facets: AttributesDataModel
