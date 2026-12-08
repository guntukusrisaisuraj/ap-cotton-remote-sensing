# Model Architecture Comparison

- **Standard U-Net**: Simple baseline, but merges adjacent small fields.
- **Boundary-Aware U-Net (e.g., Psi-Net / BsiNet / FTW PRUE)**: Recommended; explicitly models interior, boundary, and distance transform.
- **Instance Segmentation (Mask R-CNN / SAM-based)**: Strongest for individual field instances, but requires high-resolution imagery for sub-hectare AP fields.
