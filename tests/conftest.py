import pytest

from bibnim.datasets import make_demo_data


@pytest.fixture(scope="session")
def demo_dir(tmp_path_factory):
    return make_demo_data(tmp_path_factory.mktemp("demo"), answer_key=True)
