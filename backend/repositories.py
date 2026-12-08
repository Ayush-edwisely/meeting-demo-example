from typing import List, Optional
from models import Todo

class TodoAlreadyExistsException(Exception):
    """Raised when a todo with the same title already exists"""
    pass

class TodoNotFoundException(Exception):
    """Raised when a todo is not found"""
    pass

class TodoRepository:
    """Repository pattern for todo data access - handles database operations"""

    @staticmethod
    def find_all() -> List[Todo]:
        """Find all todos from the database"""
        return list(Todo.select())

    @staticmethod
    def count(completed: Optional[bool] = None) -> int:
        """Count todos, optionally only completed or only pending ones"""
        query = Todo.select()
        if completed is not None:
            query = query.where(Todo.completed == completed)
        return query.count()

    @staticmethod
    def find_by_id(todo_id: int) -> Todo:
        """Find a todo by ID"""
        try:
            return Todo.get(Todo.id == todo_id)
        except Todo.DoesNotExist:
            raise TodoNotFoundException(f"Todo with id '{todo_id}' not found")

    @staticmethod
    def create(title: str, description: str = '') -> Todo:
        """Create a new todo in the database"""
        if Todo.select().where(Todo.title == title).exists():
            raise TodoAlreadyExistsException(f"Todo with title '{title}' already exists")
        return Todo.create(title=title, description=description)

    @staticmethod
    def save(todo: Todo) -> Todo:
        """Save a todo to the database"""
        todo.save()
        return todo

    @staticmethod
    def delete_completed() -> int:
        """Delete all completed todos, return how many were removed"""
        return Todo.delete().where(Todo.completed == True).execute()

    @staticmethod
    def delete_by_id(todo_id: int) -> bool:
        """Delete a todo by ID"""
        todo = TodoRepository.find_by_id(todo_id)
        todo.delete_instance()
        return True
