#set page(paper: "a4", margin: (x: 2cm, y: 2.5cm))
#set text(font: ("Noto Serif", "Noto Serif Tibetan"), size: 11pt)

#align(center)[
  #text(size: 20pt, weight: "bold", fill: rgb("#990000"))[
    Tertön Sogyal Dakini Script OpenType Font Specimen
  ]
  #v(2pt)
  #text(size: 13pt, fill: rgb("#555555"))[
    *DakiniScript-Regular.otf* (Version 1.000, SIL Open Font License 1.1)
  ]
  #v(10pt)
]

== 1. Vector OpenType Rendering via PUA & Unicode

#let dakini(body) = text(font: "Dakini Script", size: 26pt, fill: rgb("#111111"), body)

#table(
  columns: (30%, 35%, 35%),
  align: (center, center, center),
  table.header([*Tibetan Plaintext*], [*Wylie Phonetics*], [*Dakini OpenType Font*]),
  table.hline(),
  [བླ་མ་དངོས་གྲུབ༔], [_bla ma dngos grub:_], dakini[\u{E010}\u{E001}\u{E012}\u{E011}\u{E000}],
  [ཤྲཱི་བཛྲ་པཱ་ཎི་ཡེ༔], [_śrī vajra pā ṇi ye:_], dakini[\u{E013}\u{E014}\u{E02A}\u{E02B}\u{E02C}\u{E000}],
  [གུ་རུ་སྤྲུལ་པའི་སྐུ], [_gu ru sprul pa'i sku_], dakini[\u{E018}\u{E019}\u{E01A}\u{E01E}\u{E01B}],
  [ཤྲཱི་པདྨ་ཀྲོ་དྷཱ་བཛྲ་ཡ༔], [_śrī padma kro dhā vajra ya:_], dakini[\u{E013}\u{E015}\u{E016}\u{E017}\u{E014}\u{E009}\u{E000}],
  [ཨོཾ༔ བླ་མ་ཡི་དམ], [_oṃ: bla ma yi dam_], dakini[\u{E029}\u{E000} \u{E010}\u{E001}\u{E02E}\u{E02F}],
  [ཟབ་ཏིག་ཉམས་ལེན], [_zab tig nyams len_], dakini[\u{E01F}\u{E020}\u{E021}\u{E022}],
  [གྱི་མཐིལ་བཞུགས་སོ༔ གུཧྱ༔], [_gyi mthil bzhugs so: guhya:_], dakini[\u{E023}\u{E024}\u{E025}\u{E026} \u{E027}\u{E000}],
)

#v(15pt)
== 2. Side-by-Side Comparison: Authentic Manuscript vs. Vector Font

#grid(
  columns: (1fr, 1fr),
  gutter: 20pt,
  [
    *A. Original 1890s Woodblock/Scroll Scan (Raster Bitmap):*
    #image("images/dakini_63db4477195a.png", width: 90%)
    _From text 01 - Ka/A-36.md (Lama Ngodrup Chapter Header)_
  ],
  [
    *B. Scalable OpenType Vector Font Output:*
    #v(6pt)
    #dakini[\u{E010} \u{E001} \u{E012} \u{E011}]
    #v(4pt)
    _Rendered via Typst using DakiniScript-Regular.otf at 26pt_
  ]
)

#v(20pt)
== 3. Full Syllabary Glyph Inventory

#grid(
  columns: (1fr, 1fr, 1fr, 1fr),
  gutter: 12pt,
  [#dakini[\u{E010}] #v(-10pt) `bla` (U+E010)],
  [#dakini[\u{E001}] #v(-10pt) `ma` (U+E001)],
  [#dakini[\u{E012}] #v(-10pt) `dngos` (U+E012)],
  [#dakini[\u{E011}] #v(-10pt) `grub` (U+E011)],

  [#dakini[\u{E013}] #v(-10pt) `śrī` (U+E013)],
  [#dakini[\u{E014}] #v(-10pt) `vajra` (U+E014)],
  [#dakini[\u{E015}] #v(-10pt) `padma` (U+E015)],
  [#dakini[\u{E016}] #v(-10pt) `kro` (U+E016)],

  [#dakini[\u{E017}] #v(-10pt) `dhā` (U+E017)],
  [#dakini[\u{E018}] #v(-10pt) `gu` (U+E018)],
  [#dakini[\u{E019}] #v(-10pt) `ru` (U+E019)],
  [#dakini[\u{E01A}] #v(-10pt) `sprul` (U+E01A)],

  [#dakini[\u{E01B}] #v(-10pt) `sku` (U+E01B)],
  [#dakini[\u{E01C}] #v(-10pt) `dbyer` (U+E01C)],
  [#dakini[\u{E01D}] #v(-10pt) `med` (U+E01D)],
  [#dakini[\u{E01E}] #v(-10pt) `pa'i` (U+E01E)],

  [#dakini[\u{E01F}] #v(-10pt) `zab` (U+E01F)],
  [#dakini[\u{E020}] #v(-10pt) `tig` (U+E020)],
  [#dakini[\u{E021}] #v(-10pt) `nyams` (U+E021)],
  [#dakini[\u{E022}] #v(-10pt) `len` (U+E022)],

  [#dakini[\u{E029}] #v(-10pt) `oṃ` (U+E029)],
  [#dakini[\u{E027}] #v(-10pt) `guhya` (U+E027)],
  [#dakini[\u{E028}] #v(-10pt) `nama` (U+E028)],
  [#dakini[\u{E000}] #v(-10pt) `༔` (U+E000)],
)
