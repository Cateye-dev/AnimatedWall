# Third-party software

The code in this repository is written for Animated Wall and is licensed under MIT (see LICENSE). The exception is the folder
`animated_wall/model`: it holds other people's work, with their license texts next to it. Animated Wall uses it to find the
sky, the water, people and other places on a picture without the internet.

| Component | License | Where it comes from |
|---|---|---|
| EfficientViT-Seg B1, weights trained on ADE20K, converted to ONNX (`model.onnx`) | Apache License 2.0 | https://huggingface.co/han-cai/efficientvit-seg, https://github.com/mit-han-lab/efficientvit |
| Anime-Face-Segmentation, UNet weights converted to ONNX, half precision (`parts.onnx`): hair, eyes, skin and clothes of a drawn character | MIT, Copyright (c) 2025 siyeong | https://github.com/siyeong0/Anime-Face-Segmentation |
| anime-face-detector, HRNetV2 landmark weights converted to ONNX, half precision (`points.onnx`): 28 points of a drawn face | MIT, Copyright (c) 2021 hysts | https://github.com/hysts/anime-face-detector, https://huggingface.co/hysts/anime-face-detector-hrnetv2 |
| ONNX Runtime Web 1.31.1 (`ort.*`, `ort-wasm-*`) | MIT, and the licenses of the libraries inside it | https://github.com/microsoft/onnxruntime |

The first model was trained on the ADE20K data set. Its pictures are for non-commercial research only and are not part of this
repository or of the program. The authors of the two models for drawn faces do not say which pictures they were trained on and
provide them "as is".

The built program for Windows also contains these components. The license texts of everything are in the `licenses` folder next
to the program.

| Component | License | Where it comes from |
|---|---|---|
| Python | PSF License | https://www.python.org |
| pywebview | BSD-3-Clause | https://github.com/r0x0r/pywebview |
| Microsoft WebView2 SDK (two libraries and the loader, shipped with pywebview) | BSD-style, Microsoft Corporation | https://www.nuget.org/packages/Microsoft.Web.WebView2 |
| pythonnet, clr_loader | MIT | https://github.com/pythonnet |
| Pillow and the image libraries inside it | MIT-CMU and others, listed in its license file | https://github.com/python-pillow/Pillow |
| bottle | MIT | https://bottlepy.org |
| proxy_tools | MIT | https://pypi.org/project/proxy_tools |
| cffi, pycparser | MIT-0, BSD-3-Clause | https://github.com/python-cffi/cffi, https://github.com/eliben/pycparser |
| typing_extensions | PSF License | https://github.com/python/typing_extensions |
| PyInstaller bootloader | GPL with an exception that allows distributing built programs under any license | https://pyinstaller.org |

Animated Wall works together with Lively Wallpaper and Wallpaper Engine but does not contain any of their code or files.
ChatGPT, Gemini, Claude, Lively Wallpaper, Wallpaper Engine and Steam are trademarks of their owners. This project is not
affiliated with them.
