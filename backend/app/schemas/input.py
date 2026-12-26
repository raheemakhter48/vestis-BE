from pydantic import BaseModel, Field


class Credentials(BaseModel):
    email: str = Field(max_length=180)
    password: str = Field(min_length=10, max_length=128)
    slug: str = ""
    name: str = ""


class Product(BaseModel):
    handle: str = Field(pattern="^[a-z0-9-]{1,255}$")
    name: str = Field(min_length=1, max_length=255)
    category: str = Field(min_length=1, max_length=255)
    color: str = Field(pattern="^#[a-fA-F0-9]{6}$")
    variants: dict[str, str] = Field(min_length=1, max_length=2048)
    enabled: bool = True
    details: dict | None = None
