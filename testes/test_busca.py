from nucleo.busca import BM25


def test_model_filter_does_not_return_unrelated_text():
    docs = [
        {
            "product_id": "board-a",
            "title": "Placa A",
            "text": "memória DDR4",
            "section": "Memória",
        }
    ]
    search = BM25(docs)
    assert search.recuperar("parafuso gabinete", "board-a") == []
    assert search.recuperar("DDR4", "board-a")[0]["product_id"] == "board-a"
    assert search.recuperar("DDR4", "board-b") == []
