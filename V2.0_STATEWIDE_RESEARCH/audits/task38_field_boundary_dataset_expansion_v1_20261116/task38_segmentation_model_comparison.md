# Task 38 Segmentation Model Comparison

- **Recommended Baseline**: **Boundary-Aware U-Net (or PRUE-Net)** with ResNet34/EfficientNet-B4 encoder.
- **Input Channels**: Curated subset of the 94-band S1+S2 stack (10 m RGB+NIR, NDVI/EVI/NDWI, and S1 VV/VH dB across W1–W4) to avoid redundant/noisy 20 m bands.
- **Loss**: Dice + Binary Cross-Entropy + Boundary Loss.
