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
