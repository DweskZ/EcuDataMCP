import pytest

from helpers.smoke_status import degraded_source
from helpers.sources import gremios_client


async def test_a_wait_page_is_a_known_outage_not_an_empty_list(monkeypatch):
    async def wait_page(url, **kwargs):
        return b"<script>setTimeout(function(){window.location.reload()}, 5000)</script>", False

    monkeypatch.setattr(gremios_client, "download_bytes", wait_page)
    with pytest.raises(ValueError, match="página de espera") as info:
        await gremios_client._page(gremios_client._EXPORDATA_URL)
    assert degraded_source(str(info.value)) == "fedexpor_wait_page"
