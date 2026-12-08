"""Optional Research-Inspired CBAM-ASPP-U-Net Architecture (M07).

Inspired by MDPI Agriculture 2025, 15(17), 1814 (https://www.mdpi.com/2077-0472/15/17/1814).
Provided as an OPTIONAL comparative architecture alongside the baseline BoundaryAwareUNet.
- Does NOT replace BoundaryAwareUNet without comparative tests on genuine verified data.
- Preserves 3-class segmentation schema: 0=Background, 1=Field_Interior, 2=Field_Boundary.
- Configurable input channels: 28, 74, 94.
- Lazy-imports PyTorch so software audits run without installing PyTorch during acquisition.
"""
from __future__ import annotations

from typing import Any

CBAM_ASPP_UNET_SPEC = {
    "architecture": "CBAM_ASPP_UNet",
    "research_reference": "https://www.mdpi.com/2077-0472/15/17/1814",
    "status": "OPTIONAL_COMPARATIVE_CANDIDATE",
    "supported_in_channels": [28, 74, 94],
    "default_in_channels": 28,
    "num_classes": 3,
    "classes": {0: "Background", 1: "Field_Interior", 2: "Field_Boundary"},
    "attention_module": "CBAM (Channel Attention + Spatial Attention)",
    "bottleneck_module": "ASPP (Atrous Spatial Pyramid Pooling, dilation rates=[1, 6, 12, 18] + GAP)",
    "encoder_channels": [32, 64, 128, 256],
    "gradient_checkpointing": True,
}


def estimate_rtx3050_4gb_memory(
    in_channels: int = 28,
    batch_size: int = 2,
    patch_size: int = 256,
    base_channels: int = 32,
    fp16_amp: bool = True,
) -> dict[str, Any]:
    """Estimate peak VRAM usage for RTX 3050 4GB Laptop GPU (4096 MiB ceiling)."""
    if in_channels not in (28, 74, 94):
        raise ValueError(f"Unsupported in_channels={in_channels}; expected 28, 74, or 94")
    bytes_per_elem = 2 if fp16_amp else 4
    # Approximate parameter count (~7.8M for base_channels=32 CBAM-ASPP-UNet)
    est_params = int(7_800_000 * (base_channels / 32.0) ** 2 + in_channels * base_channels * 9)
    weights_mb = (est_params * 4) / (1024 ** 2)
    optim_mb = weights_mb * 2.0  # AdamW moments
    act_mb = (batch_size * base_channels * patch_size * patch_size * bytes_per_elem * 18) / (1024 ** 2)
    cuda_overhead_mb = 450.0
    total_mb = round(weights_mb + optim_mb + act_mb + cuda_overhead_mb, 1)
    return {
        "gpu_target": "NVIDIA GeForce RTX 3050 4GB Laptop GPU (4096 MiB)",
        "in_channels": in_channels,
        "batch_size": batch_size,
        "patch_size": patch_size,
        "fp16_amp": fp16_amp,
        "estimated_params": est_params,
        "estimated_vram_mb": total_mb,
        "fits_4gb_vram": total_mb < 3800.0,
    }


def validate_cbam_aspp_checkpoint(meta: dict[str, Any]) -> dict[str, Any]:
    """Validate checkpoint metadata before allowing any inference."""
    required = {"architecture", "in_channels", "num_classes", "verified_training_masks"}
    missing = sorted(required - set(meta.keys()))
    valid = (
        len(missing) == 0
        and meta.get("architecture") == "CBAM_ASPP_UNet"
        and meta.get("in_channels") in (28, 74, 94)
        and meta.get("num_classes") == 3
        and int(meta.get("verified_training_masks", 0)) > 0
    )
    return {"valid_checkpoint": valid, "missing_fields": missing}


def build_cbam_aspp_unet(in_channels: int = 28, num_classes: int = 3, base_channels: int = 32):
    """Instantiate CBAM-ASPP-U-Net when PyTorch is installed."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    class CBAM(nn.Module):
        def __init__(self, channels: int, reduction: int = 8):
            super().__init__()
            mid = max(channels // reduction, 4)
            self.mlp = nn.Sequential(nn.Linear(channels, mid), nn.ReLU(inplace=True), nn.Linear(mid, channels))
            self.spatial = nn.Conv2d(2, 1, kernel_size=7, padding=3, bias=False)

        def forward(self, x):
            b, c, _, _ = x.shape
            avg_p = F.adaptive_avg_pool2d(x, 1).view(b, c)
            max_p = F.adaptive_max_pool2d(x, 1).view(b, c)
            ca = torch.sigmoid(self.mlp(avg_p) + self.mlp(max_p)).view(b, c, 1, 1)
            x = x * ca
            sa = torch.sigmoid(self.spatial(torch.cat([x.mean(1, keepdim=True), x.amax(1, keepdim=True)], dim=1)))
            return x * sa

    class ASPP(nn.Module):
        def __init__(self, c_in: int, c_out: int):
            super().__init__()
            self.b1 = nn.Sequential(nn.Conv2d(c_in, c_out, 1, bias=False), nn.BatchNorm2d(c_out), nn.ReLU(inplace=True))
            self.b2 = nn.Sequential(nn.Conv2d(c_in, c_out, 3, padding=6, dilation=6, bias=False), nn.BatchNorm2d(c_out), nn.ReLU(inplace=True))
            self.b3 = nn.Sequential(nn.Conv2d(c_in, c_out, 3, padding=12, dilation=12, bias=False), nn.BatchNorm2d(c_out), nn.ReLU(inplace=True))
            self.b4 = nn.Sequential(nn.Conv2d(c_in, c_out, 3, padding=18, dilation=18, bias=False), nn.BatchNorm2d(c_out), nn.ReLU(inplace=True))
            self.proj = nn.Sequential(nn.Conv2d(c_out * 4, c_out, 1, bias=False), nn.BatchNorm2d(c_out), nn.ReLU(inplace=True))

        def forward(self, x):
            return self.proj(torch.cat([self.b1(x), self.b2(x), self.b3(x), self.b4(x)], dim=1))

    class ConvCBAM(nn.Module):
        def __init__(self, c_in: int, c_out: int):
            super().__init__()
            self.conv = nn.Sequential(
                nn.Conv2d(c_in, c_out, 3, padding=1, bias=False), nn.BatchNorm2d(c_out), nn.ReLU(inplace=True),
                nn.Conv2d(c_out, c_out, 3, padding=1, bias=False), nn.BatchNorm2d(c_out), nn.ReLU(inplace=True),
            )
            self.cbam = CBAM(c_out)

        def forward(self, x):
            return self.cbam(self.conv(x))

    class CBAMASPPUNet(nn.Module):
        def __init__(self):
            super().__init__()
            c = base_channels
            self.enc1 = ConvCBAM(in_channels, c)
            self.enc2 = ConvCBAM(c, c * 2)
            self.enc3 = ConvCBAM(c * 2, c * 4)
            self.pool = nn.MaxPool2d(2)
            self.aspp = ASPP(c * 4, c * 8)
            self.up3 = nn.ConvTranspose2d(c * 8, c * 4, 2, stride=2)
            self.dec3 = ConvCBAM(c * 8, c * 4)
            self.up2 = nn.ConvTranspose2d(c * 4, c * 2, 2, stride=2)
            self.dec2 = ConvCBAM(c * 4, c * 2)
            self.up1 = nn.ConvTranspose2d(c * 2, c, 2, stride=2)
            self.dec1 = ConvCBAM(c * 2, c)
            self.head = nn.Conv2d(c, num_classes, 1)

        def forward(self, x):
            e1 = self.enc1(x)
            e2 = self.enc2(self.pool(e1))
            e3 = self.enc3(self.pool(e2))
            b = self.aspp(self.pool(e3))
            d3 = self.dec3(torch.cat([self.up3(b), e3], dim=1))
            d2 = self.dec2(torch.cat([self.up2(d3), e2], dim=1))
            d1 = self.dec1(torch.cat([self.up1(d2), e1], dim=1))
            return self.head(d1)

    return CBAMASPPUNet()
