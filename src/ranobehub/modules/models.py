from datetime import datetime

from pydantic import BaseModel, ConfigDict

class EphemeralChapterDataModel(BaseModel):

	scheduled_at: datetime | None = None

class MemberDetailsModel(BaseModel):
	"""Member details model."""

	model_config = ConfigDict(extra = "ignore")

	name: str
	avatarUrl: str | None
	isAi: bool

class TranslationOptionsModel(BaseModel):
	"""Translation options model."""

	model_config = ConfigDict(extra = "ignore")

	slug: str
	name: str
	isDefault: bool
	isPreferred: bool
	members: tuple[str, ...]
	memberDetails: tuple[MemberDetailsModel, ...] = ()

class ChapterModel(BaseModel):
	"""Chapter model."""

	model_config = ConfigDict(extra = "ignore")

	id: int
	volume: int | float
	number: int | float
	title: str
	adultContent: bool
	volumeTitle: str | None
	isFirstBookChapter: bool
	isFirstVolumeChapter: bool
	html: str
	aiTranslation: dict | None = None

class BranchChapterModel(BaseModel):
	"""Branch chapter model."""

	model_config = ConfigDict(extra = "ignore")

	id: int
	bookId: int
	volume: int | float
	number: int | float
	title: str
	hasImages: bool
	publishedAt: datetime
	scheduledFor: datetime | None
	isDraft: bool
	translationQueued: bool
	translationOptions: tuple[TranslationOptionsModel, ...]
	paid: bool = False

class ChaptersModel(BaseModel):
	"""Chapters response model."""

	model_config = ConfigDict(extra = "ignore")

	items: tuple[BranchChapterModel, ...]
	total: int
