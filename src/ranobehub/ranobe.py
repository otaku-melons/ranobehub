import posixpath
import re
from typing import TYPE_CHECKING, Literal, override
from urllib.parse import parse_qs, urlparse

import orjson
from bs4 import BeautifulSoup, NavigableString, Tag
from pydantic import TypeAdapter

from melon.core import exceptions
from melon.core.base.formats.base_format.branch import Branch
from melon.core.base.formats.base_format.enums import Status
from melon.core.base.formats.base_format.person import Person
from melon.core.base.formats.ranobe.chapter import Chapter
from melon.core.base.formats.ranobe.enums import ChapterType
from melon.core.base.parser.presets import BaseRanobeParser
from melon.core.base.structs.image import ImageData, ImageType
from melon.core.html.elements import Paragraph
from melon.core.html.enums import Align
from melon.core.html.footnote import Footnote
from melon.sdk.chapter_header_parser import ChapterHeaderParser
from melon.sdk.html_parser import HyperTextParser

from .modules.models import (
	BranchChapterModel,
	ChapterModel,
	ChaptersModel,
	EphemeralChapterDataModel,
)

if TYPE_CHECKING:
	from bs4._typing import AttributeValueList

	from melon.core.base.parser.structs import AmendResult
	from melon.core.html.base_elements import BaseElement

	from . import SourceOperator as SourceOperator
	from .settings.custom import CustomSettingsModel  # noqa: F401

class Parser(BaseRanobeParser["SourceOperator", "CustomSettingsModel"]):
	"""Ranobe parser."""

	@property
	def chapter_header_parser(self) -> ChapterHeaderParser:
		"""Chapter header parser."""

		return self.__chapter_header_parser

	@property
	def html_parser(self) -> HyperTextParser:
		"""HTML elements parser."""

		return self.__html_parser

	@override
	def _amend(self, branch: Branch, chapter: Chapter) -> "AmendResult | None":
		"""
		Amend chapter content.

		Args:
			branch (Branch): Branch.
			chapter (Chapter): Chapter

		Returns:
			AmendResult | None: Amend result or `None` if success (result will be automatically created based on chapter content).
		"""

		self.__fill_chapter_elements(chapter)

	@override
	def _parse(self):
		"""Parse title data without chapters content."""

		self.__parse_main_data()

	@override
	def _post_init(self):
		"""Execute after instance initialization."""

		self.__html_parser: HyperTextParser = HyperTextParser(self.settings.common.pretty)
		self.__chapter_header_parser: ChapterHeaderParser = ChapterHeaderParser()
		self.__chapter_header_parser.load_keywords_presets("rus")

	def __clear_novel_word(self, text: str) -> str:
		"""
		Replace words `"Новелла"` and `"Novel"` in parentheses.

		Args:
			text (str): Processable text.

		Returns:
			str: Cleared text.
		"""

		text = text.replace("(Новелла)", "")
		text = text.replace("(Novel)", "")
		text = text.rstrip()

		return text

	def __extract_json_from_next_push(self, text: str, classificator_type: Literal["genres", "tags"]) -> list[dict] | None:
		"""
		Extract and deserialize classificators data.

		Args:
			text (str): Data script.
			classificator_type (Literal["genres", "tags"]): Classificator type.

		Returns:
			list[dict] | None: Classificator data or `None` if not found.
		"""

		matches = re.search(rf'\\?"{classificator_type}\\?"\s*:\s*(\[.*?\]\s*(?=\s*,\s*\\?"(labels|children)\\?"))', text, re.DOTALL)

		if matches:
			classificators_json: str = matches.group(1)
			classificators_json = classificators_json.replace("\\\"", "\"")

			return orjson.loads(classificators_json)

	def __extract_images_from_tag(self, tag: Tag) -> tuple[ImageData, ...]:
		"""
		Extract images data from tag.

		Args:
			tag (Tag): HTML tag.

		Returns:
			tuple[ImageData, ...]: Images data.
		"""

		images: list[ImageData] = []

		for image in tag.find_all("img"):

			if not image.has_attr("src"):
				self.portals.printer.warning("Image without source found. Skipped.")
				continue

			source: str = str(image["src"])

			if source.startswith(".."):
				source = posixpath.normpath("/" + source)

			if not source.startswith("http"):
				source = f"https://{self.source_operator.domain}{source}"

			image["src"] = source
			image_data: ImageData | None = self.html_parser.parse_image(image)

			if not image_data:
				self.portals.printer.debug("Cant't parse image.")
				continue

			images.append(image_data)
			image.decompose()

		return tuple(images)

	def __fill_chapter_elements(self, chapter: Chapter):  # noqa: C901
		"""
		Fill chapter by elements.

		Args:
			chapter (Chapter): Ranobe chapter.
		"""

		response = self.requestor.get(f"https://{self.source_operator.domain}/api/chapters/{chapter.id}")

		# Skip paid chapter (without subscription access).
		if response.status_code == 402:
			return

		# Skip scheduled paid chapters.
		if response.status_code == 404 and chapter.get_validated_ephemeral_data(EphemeralChapterDataModel).scheduled_at:
			return

		if not response.ok or not response.json:
			self.portals.request_error(response, "Unable get chapter content.")

		adapter = TypeAdapter(ChapterModel)
		model = adapter.validate_python(response.json["chapter"])
		soup = BeautifulSoup(model.html, "html.parser")
		elements: list[BaseElement | ImageData] = []
		footnotes_data: dict[str, Footnote] = self.__get_footnotes(soup)
		tag_index: int = -1

		for element in soup.contents:
			tag_index += 1

			if not isinstance(element, Tag):
				continue

			if self.settings.common.pretty and tag_index < 3 and self.__try_parse_chapter_header(element, chapter):
				continue

			match element.name:

				case "blockquote":
					self.__transform_footnotes(element, footnotes_data)
					blockquote = self.html_parser.parse_blockquote(element)

					if blockquote:
						elements.append(blockquote)

				case "figure":
					if images := self.__extract_images_from_tag(element):
						elements.extend(images)

				case "ol" | "ul":
					for child in element.find_all("li"):
						elements.extend(self.html_parser.parse_paragraphs(child, allow_footnotes = True))

				case "p":
					images: tuple[ImageData, ...] = self.__extract_images_from_tag(element)

					self.__transform_footnotes(element, footnotes_data)
					elements.extend(self.html_parser.parse_paragraphs(element, allow_footnotes = True))

					if images:
						elements.extend(images)

				case "hr":
					line = Paragraph("* * *")
					line.set_align(Align.Center)
					elements.append(line)

				case "h3" | "h4" | "h5" | "h6":
					self.__transform_footnotes(element, footnotes_data)
					header: BaseElement | None = self.html_parser.parse_header(element)

					if header:
						elements.append(header)

		chapter.set_elements(elements)

	def __get_another_names(self, soup: BeautifulSoup):
		"""
		Get another names.

		Args:
			soup (BeautifulSoup): Title page.
		"""

		tag: Tag | None = soup.find("p", {"class": "book-original-title"})

		if tag:
			another_name: str = self.__clear_novel_word(tag.get_text())
			self.title.data.add_another_name(another_name)

	def __get_age_limit(self):
		"""Get age limit by tags."""

		if "18+" in self.title.data.tags:
			self.title.data.set_age_limit(18)

	def __get_authors(self, soup: BeautifulSoup):
		"""
		Get authors.

		Args:
			soup (BeautifulSoup): Title page.
		"""

		tags: tuple[Tag, ...] = tuple(soup.find_all("a", {"class": "book-credit-chip is-author"}))

		for tag in tags:
			strong: Tag | None = tag.find("strong")

			if not strong:
				continue

			author: str = strong.get_text()
			author = author.replace("\u3000", " ")
			self.title.data.add_author(author)

	def __get_branches(self):
		"""
		Get title branches.

		For now parsed only main branch, because of

		Raises:
			ParsingError: Unable get title ID.
		"""

		LIMIT: int = 180

		page: int = 0
		params: dict[str, int] ={
			"offset": 0,
			"limit": LIMIT,
		}

		if not self.title.data.id:
			raise exceptions.parsing.ParsingError("Unable get title ID.")

		branch: Branch = Branch(self.title.data.id)

		while True:
			response = self.requestor.get(f"https://{self.source_operator.domain}/api/books/{self.title.data.id}/chapters", params = params)

			if not response.ok or not response.json:
				self.portals.request_error(response, "Unable to request branch data.")

			adapter = TypeAdapter(ChaptersModel)
			model = adapter.validate_python(response.json)

			if not model.items:
				break

			for item in model.items:
				buffer = Chapter(self, item.id)
				buffer.set_volume(item.volume)
				buffer.set_is_paid(item.paid)
				buffer.set_workers(tuple(
					member
					for options in item.translationOptions
					for member in options.members
					if member != "Неизвестно"
				))

				parsed_header = self.chapter_header_parser.parse(item.title)
				buffer.set_chapter_type(parsed_header.chapter_type)

				if buffer.type in (None, ChapterType.chapter):
					buffer.set_number(parsed_header.number)

				if self.settings.common.pretty:
					buffer.set_name(parsed_header.name)
				else:
					buffer.set_name(item.title)

				if self.settings.custom.check_for_ai:
					buffer.extra_data.set("is_ai", self.__is_ai_chapter(item))

				buffer.set_ephemeral_data(EphemeralChapterDataModel(scheduled_at = item.scheduledFor))
				branch.add_chapter(buffer)

			page += 1
			params["offset"] = page * LIMIT
			self.portals.printer.debug(f"Chapters on branch page {page} collected.")

		self.title.data.add_branch(branch)

	def __get_classificators(self, soup: BeautifulSoup):
		"""
		Get title classificators.

		Args:
			soup (BeautifulSoup): Title page.
		"""
		scripts: tuple[Tag, ...] = tuple(soup.find_all("script"))

		if not scripts:
			return

		genres: tuple[str, ...] = ()
		tags: tuple[str, ...] = ()

		for script in scripts:
			text: str = script.get_text()

			if "genres" in text:
				genres_block = re.search(r'\\?"genres\\?":\[(.*?)\]', text)

				if genres_block:
					genres = tuple(re.findall(r'\\?"title\\?":\\?"(.*?)\\?"', genres_block.group(1)))

			if "labels" in text:
				labels_block = re.search(r'\\?"labels\\?":\[(.*?)\]', text)

				if labels_block:
					tags = tuple(re.findall(r'\\?"title\\?":\\?"(.*?)\\?"', labels_block.group(1)))

			if genres or tags:
				break

		self.title.data.set_genres(genres)
		self.title.data.set_tags(tags)

	def __get_covers(self, soup: BeautifulSoup):
		"""
		Get covers.

		Args:
			soup (BeautifulSoup): Title page.
		"""

		tag: Tag | None = soup.find("div", {"class": "book-cover has-poster"})

		if not tag:
			return

		covers: list[ImageData] = []

		for image in tag.find_all("img"):
			next_link: str = str(image["src"])
			image_query: list[str] | None = parse_qs(urlparse(next_link).query).get("url")

			if not image_query:
				continue

			image_uri: str = image_query[0].split("?", maxsplit = 1)[0]
			image_data = ImageData(f"https://{self.source_operator.domain}{image_uri}", ImageType.Cover)
			covers.append(image_data)

		self.title.data.set_covers(covers)

	def __get_description(self, soup: BeautifulSoup):
		"""
		Get description.

		Args:
			soup (BeautifulSoup): Title page.
		"""

		section: Tag | None = soup.find("div", {"id": "book-description"})

		if not section:
			return

		elements: list[Paragraph] = []

		for element in section.find_all("p"):
			paragraphs = self.html_parser.parse_paragraphs(element, allow_footnotes = False)
			elements.extend(paragraphs)

		self.title.data.set_description(elements)

	def __get_footnotes(self, soup: BeautifulSoup) -> dict[str, Footnote]:
		"""
		Get footnotes from chapter content.

		Args:
			soup (BeautifulSoup): Chapter HTML.

		Returns:
			dict[str, Footnote]: Footnotes data.

		Raises:
			ParsingError: Empty footnote.
		"""

		orgered_lists: tuple[Tag, ...] = tuple(soup.find_all("ol"))

		if not orgered_lists:
			return {}

		footnotes_list = orgered_lists[-1]
		result: dict[str, Footnote] = {}

		for list_element in footnotes_list.find_all("li"):

			if not list_element.has_attr("id"):
				continue

			anchor: Tag | None = list_element.find("a")
			footnote_id: str = str(list_element["id"])

			if anchor and anchor.get_text().strip() == "↑":
				anchor.decompose()

			footnote_elements: list[Paragraph | ImageData] = []

			for child in list_element.contents:

				# Can any other elements be placed in RanobeHub footnote?
				if isinstance(child, NavigableString) and child.text.strip():
					footnote_elements.append(Paragraph(str(child)))
					continue

			if not footnote_elements:
				raise exceptions.parsing.ParsingError("Empty footnote.")

			result[footnote_id] = Footnote(tuple(footnote_elements), footnote_id)

		if result:
			footnotes_list.decompose()

		return result

	def __get_id(self, soup: BeautifulSoup):
		"""
		Get title ID.

		Args:
			soup (BeautifulSoup): Title page.

		Raises:
			ParsingError: Unable parse title ID
		"""

		tag: Tag | None = soup.find("a", {"data-book-transition-id": True})

		if not tag:
			raise exceptions.parsing.ParsingError("Unable parse title ID.")

		title_id: int = int(str(tag["data-book-transition-id"]))
		self.title.data.set_id(title_id)

	def __get_localized_name(self, soup: BeautifulSoup):
		"""
		Get localized name.

		Args:
			soup (BeautifulSoup): Title page.
		"""

		tag: Tag | None = soup.find("h1", {"class": "book-title-cyrillic"})

		if tag:
			localized_name: str = self.__clear_novel_word(tag.get_text())
			self.title.data.set_localized_name(localized_name)

	def __get_original_language(self, soup: BeautifulSoup):
		"""
		Get original language.

		Args:
			soup (BeautifulSoup): Title page.
		"""

		tag: Tag | None = soup.find("a", {"class": "book-kicker-country"})

		if not tag:
			return

		uri: str = str(tag["href"])
		country_id: int = int(uri.split("/")[-1])
		countries: dict[int, str] = {
			1: "jpn",
			2: "zho",
			3: "kor",
			4: "eng",
		}

		if country_id in countries:
			self.title.data.set_original_language(countries[country_id])

	def __get_persons_images(self, soup: BeautifulSoup) -> dict[int, ImageData]:
		"""
		Get persons images.

		Args:
			soup (BeautifulSoup): Persons page.

		Returns:
			dict[int, ImageData]: Dictionary in which key is person ID and value is image data.
		"""

		persons_images: dict[int, ImageData] = {}
		pattern: re.Pattern = re.compile(
			r'"href":"/character/(\d+)"(?:(?!/character/).)*?"src":"(/api/media/(\d+)[^"]*)"',
			re.DOTALL,
		)

		for script in soup.find_all("script"):
			text: str = script.get_text().replace(r'\"', '"')

			if not text:
				continue

			for match in pattern.finditer(text):
				person_id: int = int(match.group(1))
				image_id: str = match.group(3)

				persons_images[person_id] = ImageData(f"https://{self.source_operator.domain}/api/media/{image_id}", ImageType.Person)

		return persons_images

	def __get_persons(self):
		"""Get title persons."""

		response = self.requestor.get(f"https://{self.source_operator.domain}/ranobe/{self.title.data.slug}/characters")

		if not response.ok or not response.text:
			self.portals.request_error(response, "Unable to request persons.")

		soup = BeautifulSoup(response.text, "html.parser")
		persons_cards: tuple[Tag, ...] = tuple(soup.find_all("a", {"class": "character-card"}))
		persons_images: dict[int, ImageData] = self.__get_persons_images(soup)
		persons: list[Person] = []

		for person_card in persons_cards:
			name_header: Tag | None = person_card.find("h2")

			if not name_header:
				continue

			person_id: int = int(str(person_card["href"]).split("/")[-1])
			description_block: Tag | None = person_card.find("p")
			original_name_span: Tag | None = person_card.find("span", {"class": "muted"})
			person = Person(name_header.get_text())

			if original_name_span:
				person.add_another_name(original_name_span.get_text())

			if person_image := persons_images.get(person_id):
				person.add_image(person_image)

			description: str | None = description_block.get_text() if description_block else None
			if description:
				paragraph = Paragraph(description, allow_footnotes = False)
				person.set_description(paragraph)

			persons.append(person)

		self.title.data.set_persons(persons)

	def __get_publication_year(self, soup: BeautifulSoup):
		"""
		Get publication year.

		Args:
			soup (BeautifulSoup): Title page.
		"""

		tag: Tag | None = soup.find("a", {"class": "book-kicker-year"})

		if not tag:
			return

		value: str = tag.get_text()

		if not value.isdigit():
			return

		self.title.data.set_publication_year(int(value))

	def __get_status(self, soup: BeautifulSoup):
		"""
		Get status.

		Args:
			soup (BeautifulSoup): Title page.
		"""

		tag: Tag | None = soup.find("a", {"data-slot": "badge"})

		if not tag:
			return

		status_value: str = tag.get_text().strip()
		determinations: dict[str, Status | None] = {
			"В процессе": Status.ongoing,
			"Завершено": Status.completed,
			"Заморожено": Status.dropped,
			"Неизвестно": None,
		}

		if status_value in determinations:
			self.title.data.set_status(determinations[status_value])

	def __is_ai_chapter(self, chapter_data: BranchChapterModel) -> bool:
		"""
		Check is chapter AI translated by translation branch members.

		Args:
			chapter_data (BranchChapterModel): Chapter data.

		Returns:
			bool: `True` if AI translator in members.
		"""

		for translator in chapter_data.translationOptions:

			if translator.slug != "main":
				continue

			for member in translator.memberDetails:
				if member.isAi:
					return True

		return False

	def __parse_main_data(self):
		"""Parse title main data."""

		self.title.data.set_content_language("rus")

		soup: BeautifulSoup = self.__request_title_page()

		self.__get_id(soup)
		self.__get_original_language(soup)
		self.__get_localized_name(soup)
		self.__get_another_names(soup)
		self.__get_covers(soup)
		self.__get_authors(soup)
		self.__get_publication_year(soup)
		self.__get_description(soup)
		self.__get_status(soup)
		self.__get_classificators(soup)

		self.__get_age_limit()
		self.__get_persons()
		self.__get_branches()

	def __request_title_page(self) -> BeautifulSoup:
		"""
		Request title page.

		Returns:
			BeautifulSoup: Title page HTML.
		"""

		response = self.requestor.get(f"https://{self.source_operator.domain}/ranobe/{self.title.data.slug}")

		if not response.ok or not response.text:
			self.portals.request_error(response, "Unable request title page.")

		return BeautifulSoup(response.text, "html.parser")

	def __transform_footnotes(self, tag: Tag, footnotes: dict[str, Footnote]):
		"""
		Transform tag footnotes into Melon format.

		Args:
			tag (Tag): HTML tag.
			footnotes (dict[str, Footnote]): Footnotes data.

		Raises:
			ParsingError: Unbound footnote.
		"""

		if not footnotes:
			return

		for anchor in tag.find_all(("a", "span")):
			anchor_id: AttributeValueList | str | None = anchor.attrs.get("id")

			if not anchor_id:
				continue

			footnote_id: str = str(anchor_id).replace("ref", "note")

			if footnote_id not in footnote_id:
				raise exceptions.parsing.ParsingError(f"Unbound footnote {footnote_id}.")

			footnote_content: str = "".join(
				html
				for element in footnotes[footnote_id].elements
				if (html := element.to_html()) is not None
			)
			footnote_soup = BeautifulSoup(footnote_content, "html.parser")

			anchor.clear()
			anchor.extend(footnote_soup.contents)
			anchor.attrs["data-footnote"] = footnote_id
			del anchor.attrs["href"]
			del anchor.attrs["id"]

	def __try_parse_chapter_header(self, tag: Tag, chapter: Chapter) -> bool:
		"""
		Try parse chapter header from several first tags in chapter content.

		Args:
			tag (Tag): Tag.
			chapter (Chapter): Ranobe chapter.

		Returns:
			bool: `True` if tag has chapter data.
		"""

		text: str = tag.get_text().strip()
		result = self.chapter_header_parser.parse(text)

		if result.volume and not chapter.volume:
			chapter.set_volume(result.volume)

		if result.number and not chapter.number:
			chapter.set_number(result.number)

			if result.name and not chapter.name:
				chapter.set_name(result.name)

		if all((
			result.number,
			chapter.number,
			result.number != chapter.number,
		)):
			self.portals.printer.warning(f"Chapter [b]{chapter.id}[/b] content redefining number: API gives {chapter.number}, text contains {result.number}.")

		return bool(result)
