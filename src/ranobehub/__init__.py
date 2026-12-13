from typing import TYPE_CHECKING, override

import orjson
from bs4 import BeautifulSoup
from pydantic import TypeAdapter

from melon.core.base.parser.enums import ContentType
from melon.core.base.source_operator import BaseSourceOperator, SourceProperties

from .models.attributes import AttributesDataModel, AttributesRootModel
from .settings.custom import CustomSettingsModel

if TYPE_CHECKING:
	from collections.abc import Sequence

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
	def _export_domain(self) -> str:
		"""Export source domain."""

		return "ranobehub.org"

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
	def _get_genres(self) -> "Sequence[str]":
		"""
		Get source genres.

		Returns:
			Sequence[str]: Source genres.
		"""

		return tuple(item.title.strip() for item in self.__request_attributes_data().tags)

	@override
	def _get_tags(self) -> "Sequence[str]":
		"""
		Get source tags.

		Returns:
			Sequence[str]: Source tags.
		"""

		return tuple(item.title.strip() for item in self.__request_attributes_data().events)

	@override
	def _is_title_exists(self, slug: str) -> bool | None:
		"""
		Check is title exists.

		Args:
			slug (str): Title slug.

		Returns:
			bool | None: Title existing status or `None` if unable check.
		"""

		response = self.requestor.get(f"https://{self.domain}/ranobe/{slug}")

		if response.ok:
			return True
		elif response.status_code == 404:
			return False

	@override
	def _post_init(self):
		"""Execute after instance initialization."""

		self.__attributes_cache: AttributesDataModel | None = None

	def __request_attributes_data(self) -> AttributesDataModel:
		"""
		Request attributes data.

		Returns:
			AttributesDataModel: Attributes data.
		"""

		if self.__attributes_cache:
			return self.__attributes_cache

		response = self.requestor.get(f"https://{self.domain}/ranobe")

		if not response.ok or not response.text:
			self.portals.request_error(response, "Unable to request catalog.")

		soup = BeautifulSoup(response.text, "html.parser")
		script: str | None = None

		for tag in soup.find_all("script"):
			text: str = tag.get_text()

			if "facets" in text:
				script = text
				break

		if not script:
			self.portals.parsing_error("Unable find attributes data.")

		facets: str = script.split("facets", maxsplit = 1)[-1].split("countries", maxsplit = 1)[0]
		facets = facets.rstrip(",\"\\")
		facets = "{\"facets" + facets + "}}"
		facets = facets.replace("\\\"", "\"")
		raw_data: dict = orjson.loads(facets)

		return TypeAdapter(AttributesRootModel).validate_python(raw_data).facets
