# Third-party software

The code in this repository is written for Animated Wall and is licensed under MIT (see LICENSE). The exception is the folder
`animated_wall/model`: it holds other people's work, with their license texts next to it. Animated Wall uses it to find the
sky, the water and other places on a picture without the internet.

| Component | License | Where it comes from |
|---|---|---|
| EfficientViT-Seg B1, weights trained on ADE20K, converted to ONNX (`model.onnx`) | Apache License 2.0 | https://huggingface.co/han-cai/efficientvit-seg, https://github.com/mit-han-lab/efficientvit |
| ONNX Runtime Web 1.31.1 (`ort.*`, `ort-wasm-*`) | MIT, and the licenses of the libraries inside it | https://github.com/microsoft/onnxruntime |

The model was trained on the ADE20K data set. Its pictures are for non-commercial research only and are not part of this
repository or of the program.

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
