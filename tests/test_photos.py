from ballon import photos


def test_namesake_born_in_another_year_is_rejected():
    assert not photos.is_footballer("Spanish footballer (born 1981)", {1998})
    assert photos.is_footballer("Spanish footballer (born 1999)", {1998})
    assert photos.is_footballer("Spanish footballer (born 1981)")


def test_author_without_signature_and_repeats():
    assert photos.plain("-- Steindy ( talk ) 16:08, 29 August 2019 (UTC)") == "Steindy"
    assert photos.plain("<span>Unknown author</span> <span>Unknown author</span>") == "Unknown author"
    assert photos.plain("Sandro Halank, Wikimedia Commons") == "Sandro Halank, Wikimedia Commons"
