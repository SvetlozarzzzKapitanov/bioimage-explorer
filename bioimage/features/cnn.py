"""Embeddings from pretrained convolutional networks (no training of our own).

The network is used only as a feature extractor: we take the activations of the
last pooling layer (before the classifier) as the image's feature vector.

* densenet121-xrv: DenseNet121 from TorchXRayVision ("densenet121-res224-all"),
  pretrained on public adult chest X-ray datasets (NIH, CheXpert, MIMIC-CXR,
  PadChest, RSNA, ...). Our pediatric dataset (Kermany et al.) is not among them.
* resnet50-imagenet: ResNet50 pretrained on ImageNet (everyday photos), used to
  check whether medical pretraining matters.
"""
import numpy as np

from ..config import MODELS_DIR
from .preprocessing import l2_normalize


TORCH_ERROR = None


def torch_available() -> bool:
    global TORCH_ERROR
    try:
        import torch  # noqa: F401
        import torchvision  # noqa: F401
        return True
    except Exception as error:    # ImportError, or OSError when torch's DLLs fail to load
        TORCH_ERROR = f"{type(error).__name__}: {error}"
        return False


class _TorchExtractor:
    batch_size = 32

    def __init__(self):
        self._model = None

    def _load(self):
        raise NotImplementedError

    def _prepare(self, batch):
        raise NotImplementedError

    def extract_batch(self, images: list[np.ndarray]) -> np.ndarray:
        import torch
        import torch.nn.functional as F
        if self._model is None:
            self._model = self._load().eval()
        # (N, 1, 256, 256) in [0, 1] -> (N, 1, 224, 224)
        batch = torch.from_numpy(np.stack(images)).unsqueeze(1)
        batch = F.interpolate(batch, size=(224, 224), mode="bilinear", align_corners=False)
        with torch.inference_mode():
            vectors = self._embed(self._prepare(batch)).cpu().numpy()
        return l2_normalize(vectors)


class XrvDenseNetExtractor(_TorchExtractor):
    name = "densenet121-xrv"
    title = "DenseNet121 (рентгенографии)"
    dim = 1024
    spec = "densenet121-res224-all:pre-v1:224:features2"

    def _load(self):
        import torchxrayvision as xrv
        local = MODELS_DIR / "torchxrayvision"         # bundled with the packaged app
        return xrv.models.DenseNet(weights="densenet121-res224-all",
                                   cache_dir=str(local) if local.is_dir() else None)

    def _prepare(self, batch):
        return batch * 2048 - 1024          # TorchXRayVision expects [-1024, 1024]

    def _embed(self, batch):
        return self._model.features2(batch)  # ReLU + global average pooling -> 1024


class ResNetImageNetExtractor(_TorchExtractor):
    name = "resnet50-imagenet"
    title = "ResNet50 (ImageNet)"
    dim = 2048
    spec = "resnet50-imagenet1k-v2:pre-v1:224:avgpool"

    def _load(self):
        import torch
        from torchvision.models import ResNet50_Weights, resnet50
        if (MODELS_DIR / "torch" / "checkpoints").is_dir():   # bundled with the packaged app
            torch.hub.set_dir(str(MODELS_DIR / "torch"))
        model = resnet50(weights=ResNet50_Weights.IMAGENET1K_V2)
        model.fc = torch.nn.Identity()       # drop the classifier, keep the 2048 pooled features
        return model

    def _prepare(self, batch):
        import torch
        mean = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
        std = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
        return (batch.repeat(1, 3, 1, 1) - mean) / std

    def _embed(self, batch):
        return self._model(batch)
