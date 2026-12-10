# Asset and dependency notices

The [MIT License](LICENSE) applies to project-authored code, documentation, and assets in this repository. This includes the editable Counter Blender sample (geometry and UVs), original figures, and the original portions of rendered and composite images.

## Counter example

The reference dataset is *Mip-NeRF 360: Unbounded Anti-Aliased Neural Radiance Fields*, Jonathan T. Barron, Ben Mildenhall, Dor Verbin, Pratul P. Srinivasan, and Peter Hedman (CVPR 2022). [Project and dataset page](https://jonbarron.info/mipnerf360/)

The [SMERF dataset notice](https://smerf-3d.github.io/) identifies the Mip-NeRF 360 photos as [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [Counter example](docs/examples/counter/README.md) reuses the photographs and material details adapted from them under that license.

| File | Source material and changes |
| --- | --- |
| `counter-photo-final.jpg` | Photographs DSCF5927, DSCF5989, DSCF6046, and DSCF5888, resized and paired with reconstruction renders. |
| `counter-material-views.jpg` | Photographs DSCF5927, DSCF5888, DSCF5964, DSCF5989, and DSCF6046, resized and laid out with renders, wireframes, and material passes. |
| `counter-progression.jpg` | Photograph DSCF5927, resized and arranged with renders from successive versions. |
| `counter-room-overview.jpg` | Reconstruction renders with local material details adapted from Counter photographs through UV projection and blending. |
| `counter-geometry.blend`, `counter-room.jpg`, `counter-rear.jpg`, `counter-wire.jpg`, `counter-uv.jpg` | Project-authored editable geometry, UVs, and inspection views. The views use neutral materials, wireframes, or a diagnostic UV grid. |

Some renders in the comparison figures also incorporate material details adapted from the photographs through UV projection and blending. When sharing a figure with source images or photo-derived details, credit Barron et al., name the Mip-NeRF 360 Counter dataset, link to the dataset and CC BY 4.0, and retain the corresponding change description. Retain the MIT notice for project-authored portions. Brand and product marks visible in the source material are subject to their respective rights.

For the full photo set and camera data, use the authors’ dataset page. The photo-derived texture atlases, source scan and splat files, and full textured scene are outside this distribution.

## External tools

Install Blender, COLMAP, OpenMVS, MVS-Texturing, and the packages listed in the skill's requirements separately as needed. Their respective license terms apply. This distribution ships the project's helper scripts.

[Blender licensing](https://www.blender.org/about/license/) · [COLMAP license](https://colmap.github.io/license.html) · [OpenMVS license](https://github.com/cdcseacave/openMVS/blob/master/LICENSE) · [MVS-Texturing license](https://github.com/nmoehrle/mvs-texturing/blob/master/LICENSE.txt)
