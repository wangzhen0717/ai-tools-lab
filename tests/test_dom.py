from api_lab.crawler.dom import build_outline


def test_outline_keeps_structure_and_removes_noise():
    html = """
    <html>
      <head>
        <title>Test Title</title>
        <meta name="description" content="Test Description">
      </head>
      <body>
        <nav>menu noise</nav>
        <div class="article">
          <h1>Hello</h1>
          <div class="content"><p>First paragraph</p></div>
          <script>alert(1)</script>
        </div>
      </body>
    </html>
    """

    outline = build_outline(html)

    assert "[title] Test Title" in outline
    assert '[meta] description="Test Description"' in outline
    assert 'class="article"' in outline
    assert "Hello" in outline
    assert "First paragraph" in outline
    assert "menu noise" not in outline
    assert "<script" not in outline


def test_outline_truncates_when_too_long():
    html = "<html><body>" + "".join(
        f'<p class="p{i}">text {i}</p>' for i in range(100)
    ) + "</body></html>"

    outline = build_outline(html, max_chars=200)

    assert "[truncated]" in outline
    assert len(outline) < 300
