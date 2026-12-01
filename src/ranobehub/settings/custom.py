from pydantic import BaseModel

class CustomSettingsModel(BaseModel):
	"""Custom parser settings model."""

	rh_session: str | None
	check_for_ai: bool = True
