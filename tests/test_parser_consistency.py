"""Property-based tests for parser consistency between fetchers.

**Feature: docker-playwright-improvements, Property 3: Parser consistency between fetchers**
**Validates: Requirements 2.3**
"""
from __future__ import annotations

from hypothesis import given, settings, assume
from hypothesis import strategies as st

from nodeseek_bot.crawler.common import process_html


# Strategy for generating valid HTML content
def html_content_strategy():
    """Generate HTML content with various structures."""
    text_content = st.text(
        alphabet=st.characters(
            whitelist_categories=("L", "N", "P", "Z"),
            blacklist_characters="<>&\"'"
        ),
        min_size=1,
        max_size=200
    )
    
    img_src = st.one_of(
        st.just("/images/test.png"),
        st.just("https://example.com/image.jpg"),
        st.just("image.png"),
        st.just(""),
    )
    
    img_data_src = st.one_of(
        st.just(""),
        st.just("/lazy/image.png"),
        st.just("https://cdn.example.com/lazy.jpg"),
    )
    
    @st.composite
    def build_html(draw):
        content = draw(text_content)
        src = draw(img_src)
        data_src = draw(img_data_src)
        
        img_tag = ""
        if src or data_src:
            attrs = []
            if src:
                attrs.append(f'src="{src}"')
            if data_src:
                attrs.append(f'data-src="{data_src}"')
            img_tag = f'<img {" ".join(attrs)} alt="test">'
        
        return f"""
        <html>
        <head><title>Test</title></head>
        <body>
            <article>
                <p>{content}</p>
                {img_tag}
            </article>
        </body>
        </html>
        """
    
    return build_html()


@settings(max_examples=100)
@given(
    html=html_content_strategy(),
    base_url=st.sampled_from([
        "https://example.com",
        "https://example.com/path/",
        "https://www.nodeseek.com/post/123",
    ])
)
def test_process_html_idempotent(html: str, base_url: str):
    """
    **Feature: docker-playwright-improvements, Property 3: Parser consistency between fetchers**
    **Validates: Requirements 2.3**
    
    Property: Processing the same HTML twice should yield identical results.
    This ensures that both HTTP and Browser fetchers using process_html()
    will produce consistent output for the same input.
    """
    result1 = process_html(html, base_url)
    result2 = process_html(html, base_url)
    
    assert result1.text == result2.text
    assert result1.html == result2.html
    assert result1.image_urls == result2.image_urls
    assert result1.is_antibot == result2.is_antibot
    assert result1.is_login_required == result2.is_login_required


@settings(max_examples=100)
@given(
    html=html_content_strategy(),
    base_url=st.sampled_from([
        "https://example.com",
        "https://example.com/path/",
    ])
)
def test_process_html_returns_valid_structure(html: str, base_url: str):
    """
    **Feature: docker-playwright-improvements, Property 3: Parser consistency between fetchers**
    **Validates: Requirements 2.3**
    
    Property: process_html always returns a valid ProcessedContent structure
    with all required fields populated.
    """
    result = process_html(html, base_url)
    
    # All fields should be present and have correct types
    assert isinstance(result.text, str)
    assert isinstance(result.html, str)
    assert isinstance(result.image_urls, list)
    assert isinstance(result.is_antibot, bool)
    assert isinstance(result.is_login_required, bool)
    
    # HTML should be preserved exactly
    assert result.html == html
    
    # All image URLs should be strings
    for url in result.image_urls:
        assert isinstance(url, str)


@settings(max_examples=100)
@given(
    base_url=st.sampled_from([
        "https://example.com",
        "https://example.com/path/",
        "https://www.nodeseek.com/post/123",
    ]),
    img_path=st.sampled_from([
        "/absolute/image.png",
        "relative/image.jpg",
        "../parent/image.gif",
        "https://cdn.example.com/external.webp",
    ])
)
def test_image_url_resolution(base_url: str, img_path: str):
    """
    **Feature: docker-playwright-improvements, Property 3: Parser consistency between fetchers**
    **Validates: Requirements 2.3**
    
    Property: Image URLs are resolved consistently regardless of whether
    they are absolute or relative paths.
    """
    html = f'<html><body><img src="{img_path}"></body></html>'
    
    result = process_html(html, base_url)
    
    # Should extract exactly one image URL
    assert len(result.image_urls) == 1
    
    resolved_url = result.image_urls[0]
    
    # Resolved URL should be absolute (start with http:// or https://)
    assert resolved_url.startswith("http://") or resolved_url.startswith("https://"), \
        f"Expected absolute URL, got: {resolved_url}"
