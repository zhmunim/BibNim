# Third-party code in `explorer-libs.min.js`

The interactive network explorer embeds a minified bundle of these open-source JavaScript
libraries, all under the MIT licence:

| Package | Version | Licence |
|---|---|---|
| graphology | 0.26.0 | MIT |
| graphology-communities-louvain | 2.0.2 | MIT |
| graphology-layout-forceatlas2 | 0.10.1 | MIT |
| graphology-layout-noverlap | 0.4.2 | MIT |
| graphology-utils | 2.5.2 | MIT |
| graphology-indices | 0.17.1 | MIT |
| sigma | 3.0.3 | MIT |
| @sigma/export-image | 3.0.0 | MIT |
| events | 3.3.0 | MIT |
| obliterator | 2.0.5 | MIT |
| mnemonist | 0.39.8 | MIT |
| pandemonium | 2.4.1 | MIT |
| file-saver | 2.0.5 | MIT |

Rebuild: `npm install graphology graphology-communities-louvain graphology-layout-forceatlas2
graphology-layout-noverlap sigma@3 @sigma/export-image@3 esbuild`, then bundle an entry file that sets
`window.BibnimLibs = { Graph, louvain, forceAtlas2, noverlap, Sigma, downloadAsPNG }` with
`esbuild entry.js --bundle --minify --format=iife --target=es2019`.

# Fonts in `fonts.css`

Latin subsets of **Spectral** (Production Type) and **IBM Plex Sans** (IBM), embedded as WOFF2 from the
`@fontsource/spectral` and `@fontsource/ibm-plex-sans` packages. Both are under the SIL Open Font
License 1.1 (https://openfontlicense.org), which allows embedding and redistribution with software.
