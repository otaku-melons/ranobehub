from typing import override

from melon.core.base.parser.enums import ContentType
from melon.core.base.source_operator import BaseSourceOperator, SourceProperties

from .settings.custom import CustomSettingsModel

class SourceOperator(BaseSourceOperator[CustomSettingsModel]):
	"""Source operator."""

	@override
	def _authorize(self):
		"""
		It is executed after `_InitializeRequestor()` and wrapped to catch `TokenExpiredError` exceptions.

		Used to set up authorization based on the _Authorization_ header.
		"""

		if self.settings.custom.rh_session:
			self.requestor.config.headers.set("cookie", f"rh_session={self.settings.custom.rh_session};")

	@override
	def _export_custom_settings_model(self) -> type[CustomSettingsModel]:
		"""
		Export custom parser settings [pydantic](https://github.com/pydantic/pydantic) model.

		Returns:
			type[BaseModel]: Custom parser settings model.
		"""

		return CustomSettingsModel

	@override
	def _export_source_properties(self) -> SourceProperties:
		"""
		Export source properties.

		Returns:
			SourceProperties: Source properties.
		"""

		return SourceProperties(
			one_cover = False,
		)

	@override
	def _get_content_type_by_slug(self, slug: str) -> ContentType:
		"""
		Get content type by title slug.

		Args:
			slug (str): Title slug.

		Returns:
			ContentType: Content type.
		"""

		return ContentType.Ranobe

	@override
	def _is_title_exists(self, slug: str) -> bool | None:
		"""
		Check is title exists.

		Args:
			slug (str): Title slug.

		Returns:
			bool | None: Title existing status or `None` if unable check.
		"""

		response = self.requestor.get(f"https://{self.manifest.domain}/ranobe/{slug}")

		if response.ok:
			return True
		elif response.status_code == 404:
			return False

		return None
