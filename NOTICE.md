# Notices

Mirum and VDM research software by Justin K. Lietz, Neuroca, Inc. Original source terms are retained. See [Mirum’s source license](docs/Mirum-LICENSE.md). This distribution grants no additional rights in the underlying work.

The cognitive measurement routines adapt the Mirum Cognitive Dashboard engine. The plotting runtime is the local, unmodified Plotly.js v3.3.1 distribution from that dashboard. Python dependencies are installed separately.

## Plotly.js

Copyright 2012–2025 Plotly, Inc.  
[Plotly.js](https://github.com/plotly/plotly.js) · MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.


## Nexus desktop components

The native source includes Dear ImGui 1.91.9, ImPlot 0.17, and the GLFW 3.3 public header from the imgui-bundle 1.6.3 source distribution, plus nlohmann/json 3.12.0. Their respective MIT and zlib notices are preserved under `native/vendor`. The Neuroca logo is the original embedded WebP from the 1.5.0 dashboard. The desktop dynamically uses the host's GLFW, OpenGL, EGL, optional WebP loader and system fonts. The Mirum runtime is external.

## Historical 1.0 materials

Prepared for Justin K. Lietz and Neuroca, Inc. for analysis of their existing Mirum and VDM research materials. Keep the package, its original source tree and observation examples with the authorized research corpus. The package includes experimental measurements, filenames, a compact native recording excerpt and historic text-analysis outputs.

Original code, historical documents and third-party assets retain their original notices. Use `python -m mirum_analysis restore -o originals` to restore their source locations, including the historical dashboard's THIRD_PARTY_NOTICES.txt. The Mirum v0.6.0-rc.1 source release identifies its terms in `vdm_rt/LICENSE.md`. The accompanying verbatim copy is [Mirum-LICENSE.md](docs/Mirum-LICENSE.md). This distribution grants no new rights in the underlying works.

Python dependencies are installed separately. Review historical code before executing it. Earlier workflows include study-specific data layout assumptions and file writes. Run originals in a disposable directory with explicit paths. Keep scientifically distinct variants and their notices together.
