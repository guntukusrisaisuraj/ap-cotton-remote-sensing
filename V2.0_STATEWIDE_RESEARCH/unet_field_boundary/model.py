"""Boundary-aware 3-class U-Net with modular ResNet34-style encoder & configurable multispectral input."""
from __future__ import annotations

DEFAULT_MODEL_SPEC = {
    "architecture": "BoundaryAwareUNet",
    "encoder": "resnet34_modular",
    "in_channels": 28,
    "num_classes": 3,
    "classes": {0: "Background", 1: "Field_Interior", 2: "Field_Boundary"},
    "encoder_channels": [64, 128, 256, 512],
    "gradient_checkpointing": True,
}

CHANNEL_CONFIGS = {
    28: {
        "name": "s2_4season_28ch",
        "in_channels": 28,
        "description": "4 seasonal windows (W1-W4) x 6 Sentinel-2 optical bands (B02,B03,B04,B08,B11,B12) + 4 QA validity masks",
        "status": "PRIMARY_ACTIVE_SCHEMA",
    },
    74: {
        "name": "s2_s1_fused_74ch",
        "in_channels": 74,
        "description": "28ch Sentinel-2 base + 46ch multi-temporal spectral indices & Sentinel-1 SAR backscatter/ratio features",
        "status": "SUPPORTED_FUTURE_EXPANSION",
    },
    94: {
        "name": "full_multisensor_94ch",
        "in_channels": 94,
        "description": "74ch S2+S1 fused stack + 20ch auxiliary topographic/temporal-derivative features",
        "status": "SUPPORTED_FUTURE_EXPANSION",
    },
}

LOSS_SPEC = {
    "name": "cross_entropy_plus_dice_plus_boundary",
    "num_classes": 3,
    "class_names": {0: "Background", 1: "Field_Interior", 2: "Field_Boundary"},
    "class_weights": [0.5, 1.0, 2.5],
    "output_activation": "softmax_over_dim_1",
    "postprocessing": "argmax_mask_plus_polygonization_unverified_only",
}


def build_unet_model(in_channels: int = 28, num_classes: int = 3, base_channels: int = 64):
    """Instantiate 3-class U-Net when PyTorch is installed."""
    import torch
    import torch.nn as nn

    class ConvBlock(nn.Module):
        def __init__(self, c_in: int, c_out: int):
            super().__init__()
            self.net = nn.Sequential(
                nn.Conv2d(c_in, c_out, 3, padding=1, bias=False),
                nn.BatchNorm2d(c_out),
                nn.ReLU(inplace=True),
                nn.Conv2d(c_out, c_out, 3, padding=1, bias=False),
                nn.BatchNorm2d(c_out),
                nn.ReLU(inplace=True),
            )

        def forward(self, x):
            return self.net(x)

    class BoundaryAwareUNet(nn.Module):
        def __init__(self):
            super().__init__()
            c = base_channels
            self.enc1 = ConvBlock(in_channels, c)
            self.enc2 = ConvBlock(c, c * 2)
            self.enc3 = ConvBlock(c * 2, c * 4)
            self.enc4 = ConvBlock(c * 4, c * 8)
            self.pool = nn.MaxPool2d(2)
            self.up3 = nn.ConvTranspose2d(c * 8, c * 4, 2, stride=2)
            self.dec3 = ConvBlock(c * 8, c * 4)
            self.up2 = nn.ConvTranspose2d(c * 4, c * 2, 2, stride=2)
            self.dec2 = ConvBlock(c * 4, c * 2)
            self.up1 = nn.ConvTranspose2d(c * 2, c, 2, stride=2)
            self.dec1 = ConvBlock(c * 2, c)
            self.head = nn.Conv2d(c, num_classes, 1)

        def forward(self, x):
            e1 = self.enc1(x)
            e2 = self.enc2(self.pool(e1))
            e3 = self.enc3(self.pool(e2))
            e4 = self.enc4(self.pool(e3))
            d3 = self.dec3(torch.cat([self.up3(e4), e3], dim=1))
            d2 = self.dec2(torch.cat([self.up2(d3), e2], dim=1))
            d1 = self.dec1(torch.cat([self.up1(d2), e1], dim=1))
            return self.head(d1)

    return BoundaryAwareUNet()
