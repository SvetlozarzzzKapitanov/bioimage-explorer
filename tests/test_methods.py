"""CNN extractors are tested with random weights, so no download is needed."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("torchvision")

from bioimage.evaluation import precision_at_k
from bioimage.features import cnn, get_extractor
from bioimage.index import ImageIndex


def random_resnet(self):
    from torchvision.models import resnet50
    model = resnet50(weights=None)
    model.fc = torch.nn.Identity()
    return model


def test_resnet_embedding_shape_and_norm(dataset, monkeypatch):
    monkeypatch.setattr(cnn.ResNetImageNetExtractor, "_load", random_resnet)
    extractor = cnn.ResNetImageNetExtractor()
    images = [np.random.default_rng(i).random((256, 256), dtype=np.float32) for i in range(3)]
    vectors = extractor.extract_batch(images)
    assert vectors.shape == (3, 2048)
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)


def test_xrv_input_range(monkeypatch):
    pytest.importorskip("torchxrayvision")
    extractor = cnn.XrvDenseNetExtractor()
    batch = torch.tensor([[[[0.0, 1.0]]]])
    prepared = extractor._prepare(batch)
    assert prepared.min() == -1024 and prepared.max() == 1024


def test_precision_at_k(dataset):
    gallery, query = dataset
    index = ImageIndex.refresh(gallery, "hog")
    queries_root = query.parent / "queries" / "stripes"
    queries_root.mkdir(parents=True)
    query.rename(queries_root / "q.png")
    queries = ImageIndex.refresh(queries_root.parent, "hog")
    metrics = precision_at_k(index, queries, ks=(1, 2))
    assert metrics["per_label"]["stripes"]["P@1"] == 1.0
    assert metrics["per_label"]["stripes"]["P@2"] == 0.5
    assert metrics["per_label"]["stripes"]["random_baseline"] == 0.5
    assert metrics["near_duplicates_over_0.99"] == 1
