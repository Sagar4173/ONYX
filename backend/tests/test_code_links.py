from tests.secret_fixtures import synthetic

from utils.code_links import source_file_url


def test_github_source_url_uses_commit_and_line():
    url = source_file_url(
        "https://github.com/acme/demo.git",
        "a" * 40,
        "app/common/includes/pdo_connection.php",
        96,
    )
    assert url == (
        "https://github.com/acme/demo/blob/"
        + ("a" * 40)
        + "/app/common/includes/pdo_connection.php#L96"
    )


def test_source_url_strips_credentials_and_rejects_traversal():
    url = source_file_url(
        synthetic("https://", "user:", "secret", "@github.com/acme/demo.git"),
        "main",
        "src/app.py",
        12,
    )
    assert url is not None
    assert "secret" not in url
    assert "user" not in url
    assert url.endswith("/blob/main/src/app.py#L12")
    assert source_file_url("https://github.com/acme/demo", "main", "../etc/passwd", 1) is None
    assert source_file_url("https://github.com/acme/demo", "main", "a\\b.py", 2).endswith(
        "/blob/main/a/b.py#L2"
    )


def test_gitlab_bitbucket_and_invalid_urls():
    assert (
        source_file_url("https://gitlab.com/acme/demo", "dev", "app.py", 7)
        == "https://gitlab.com/acme/demo/-/blob/dev/app.py#L7"
    )
    assert (
        source_file_url("https://bitbucket.org/acme/demo", "main", "app.py", 7)
        == "https://bitbucket.org/acme/demo/src/main/app.py#lines-7"
    )
    assert source_file_url("file:///etc/passwd", "main", "app.py", 1) is None
    assert source_file_url("", "main", "app.py", 1) is None
    assert source_file_url("https://github.com/acme/demo", "main", "", 1) is None
