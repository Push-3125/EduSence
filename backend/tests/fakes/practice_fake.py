"""In-memory attempt-file storage mixin extracted from production PracticeRepository (P6.5)."""

from __future__ import annotations

import uuid

from app.models.practice import AttemptFile


class InMemoryAttemptFilesMixin:
    """Mixin providing in-memory AttemptFile CRUD for fake PracticeRepository test doubles."""

    def _get_in_memory_files(self) -> dict[uuid.UUID, AttemptFile]:
        if not hasattr(self, "_in_memory_files_dict"):
            self._in_memory_files_dict: dict[uuid.UUID, AttemptFile] = {}
        return self._in_memory_files_dict

    async def add_attempt_file(
        self,
        attempt_id: uuid.UUID,
        question_id: uuid.UUID,
        user_id: uuid.UUID,
        minio_key: str,
        file_name: str,
        file_type: str,
        file_size_bytes: int,
    ) -> AttemptFile:
        attempt_file = AttemptFile(
            id=uuid.uuid4(),
            attempt_id=attempt_id,
            question_id=question_id,
            user_id=user_id,
            minio_key=minio_key,
            file_name=file_name,
            file_type=file_type,
            file_size_bytes=file_size_bytes,
        )
        self._get_in_memory_files()[attempt_file.id] = attempt_file
        return attempt_file

    async def get_attempt_file(
        self,
        file_id: uuid.UUID,
        user_id: uuid.UUID | None = None,
    ) -> AttemptFile | None:
        f = self._get_in_memory_files().get(file_id)
        if f and (user_id is None or f.user_id == user_id):
            return f
        return None

    async def count_question_files(
        self,
        attempt_id: uuid.UUID,
        question_id: uuid.UUID,
    ) -> int:
        return sum(
            1
            for f in self._get_in_memory_files().values()
            if f.attempt_id == attempt_id and f.question_id == question_id
        )

    async def list_attempt_files(
        self,
        attempt_id: uuid.UUID,
        question_id: uuid.UUID | None = None,
    ) -> list[AttemptFile]:
        return [
            f
            for f in self._get_in_memory_files().values()
            if f.attempt_id == attempt_id
            and (question_id is None or f.question_id == question_id)
        ]

    async def delete_attempt_file(
        self,
        file_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> AttemptFile | None:
        f = await self.get_attempt_file(file_id=file_id, user_id=user_id)
        if f:
            self._get_in_memory_files().pop(file_id, None)
        return f

    async def delete_all_attempt_files(
        self,
        attempt_id: uuid.UUID,
    ) -> list[AttemptFile]:
        files = await self.list_attempt_files(attempt_id=attempt_id)
        for f in files:
            self._get_in_memory_files().pop(f.id, None)
        return files
