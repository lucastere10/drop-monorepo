from pathlib import Path

import pytest
from django.test import override_settings

from core.services.pipeline import load_stored_dataframe


def test_missing_file_never_borrows_another_with_the_same_name(tmp_path: Path):
    # Uploads of all users share the folder, so an equal name may be someone else's data.
    (tmp_path / "abc_pedidos.csv").write_text("regiao,valor\nsul,1\n", encoding="utf-8")
    with (
        override_settings(LOCAL_STORAGE_ROOT=tmp_path),
        pytest.raises(ValueError, match="não está mais disponível"),
    ):
        load_stored_dataframe("missing_pedidos.csv")
