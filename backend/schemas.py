from pydantic import BaseModel, ConfigDict
from typing import Optional

class TodoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    title: str
    description: str
    completed: bool

class TodoStats(BaseModel):
    total: int
    completed: int
    pending: int

class TodoCreate(BaseModel):
    title: str
    description: Optional[str] = ''

class TodoUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    completed: Optional[bool] = None
