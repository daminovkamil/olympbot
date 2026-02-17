import parsing


async def test_get_post_extracts_entities(monkeypatch):
    html = """
    <html>
      <h1 class="headline">Новость</h1>
      <div class="news_left">
        <div class="full_text"><p>Текст новости</p></div>
      </div>
      <div class="subject_tags">
        <span class="subject_tag">#Математика</span>
      </div>
      <div class="news_right">
        <div class="olimp_for_news"><a href="/activity/10">A</a></div>
        <div class="olimp_for_news"><a href="/activity/20">B</a></div>
      </div>
    </html>
    """

    async def fake_get_page(url: str):
        return html

    monkeypatch.setattr(parsing, "get_page", fake_get_page)
    monkeypatch.setattr(
        parsing.sitedb.queries,
        "get_subjects_id_by_name",
        lambda force_refresh=False: {"Математика": 7},
    )
    monkeypatch.setattr(
        parsing.sitedb.queries,
        "get_activity_data",
        lambda force_refresh=False: {
            10: {"top_level": True, "children": [101, 102]},
            20: {"top_level": False},
        },
    )

    post = await parsing.get_post(123)
    assert post is not None
    assert post.id == 123
    assert post.title == "Новость"
    assert "Текст новости" in post.text
    assert post.subjects == {7}
    assert post.activities == {101, 102, 20}


async def test_latest_news_post_id(monkeypatch):
    html = """
    <html>
      <a href="/news/100/">A</a>
      <a href="/news/250">B</a>
      <a href="/news/150/?utm=1">C</a>
    </html>
    """

    async def fake_get_page(url: str):
        return html

    monkeypatch.setattr(parsing, "get_page", fake_get_page)

    latest_id = await parsing.latest_news_post_id()
    assert latest_id == 250
