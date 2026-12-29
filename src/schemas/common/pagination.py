from pydantic import BaseModel, Field


class PageMeta(BaseModel):
    page: int = Field(description="Current page, starting at 1", examples=[1])
    page_size: int = Field(description="Maximum items per page", examples=[20])
    total_items: int = Field(description="Items matching the filters", examples=[42])
    total_pages: int = Field(description="Pages available", examples=[3])


class PageParams(BaseModel):
    page: int = Field(default=1, ge=1, le=100_000, description="Page, starting at 1")
    page_size: int = Field(default=20, ge=1, le=100, description="Items per page")

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class Page[ItemT](BaseModel):
    items: list[ItemT] = Field(description="Items of the current page")
    meta: PageMeta = Field(description="Pagination details")

    @classmethod
    def build(cls, items: list[ItemT], total: int, params: PageParams) -> "Page[ItemT]":
        return cls(
            items=items,
            meta=PageMeta(
                page=params.page,
                page_size=params.page_size,
                total_items=total,
                total_pages=-(-total // params.page_size),
            ),
        )
