from foodscan.matching import match, similarity, tokens


def test_tokens_drop_cooking_words_and_plurals():
    assert tokens("Grilled Chicken Breasts") == {"chicken", "breast"}
    assert tokens("2 boiled eggs") == {"egg"}


def test_similar_names_match():
    assert similarity("rice", "white rice") >= 0.6
    assert similarity("grilled chicken breast", "chicken breast") == 1.0


def test_different_foods_do_not_match():
    assert similarity("brown rice", "white rice") < 0.6
    assert similarity("banana", "apple") < 0.6


def test_match_is_one_to_one_and_uses_aliases():
    labels = [["white rice", "rice"], ["chicken breast"], ["pap", "maize meal porridge"]]
    pairs = match(["chicken", "maize meal porridge", "rice", "parsley"], labels)
    assert {(i, j) for i, j, _ in pairs} == {(0, 1), (1, 2), (2, 0)}
