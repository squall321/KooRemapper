*KEYWORD
$ 회로 기판 앱의 메시(예제용으로 지은 것) — 층 판 · 가장자리 쐐기 · 껍질. kg-mm-ms
*MAT_ORTHOTROPIC_THERMAL_TITLE
core
         1 1.900E-06 2.000E+01 1.800E+01 8.000E+00      0.02      0.11      0.11
 4.000E+00 3.000E+00 3.000E+00 1.400E-05 1.500E-05 5.000E-05       2.0
       0.0       0.0       0.0       1.0       0.0       0.0
       0.0       0.0       0.0       0.0       1.0       0.0       0.0       1.0
*MAT_ORTHOTROPIC_ELASTIC_TITLE
copper
         2 8.900E-06 1.100E+02 1.100E+02 1.100E+02      0.34      0.34      0.34
 4.100E+01 4.100E+01 4.100E+01       2.0       0.0       0.0       0.0
       0.0       0.0       0.0       1.0       0.0       0.0
       0.0       0.0       0.0       0.0       1.0       0.0       0.0       1.0
*MAT_ELASTIC_TITLE
mask
         3 1.400E-06 3.000E+00       0.3
*MAT_THERMAL_ORTHOTROPIC_TITLE
core th
         1 1.900E-06       0.0       0.0       2.0
 1.000E+03 1.000E-06 1.000E-06 3.000E-07
       0.0       0.0       0.0       1.0       0.0       0.0
       0.0       1.0       0.0
*MAT_THERMAL_ISOTROPIC_TITLE
mask th
         3 1.400E-06
 1.000E+03 2.000E-07
*MAT_ADD_THERMAL_EXPANSION
         3         0 3.000E-05
*SECTION_SOLID_TITLE
BOARD
         1         1
*SECTION_SOLID_TITLE
WEDGES
         2        15
*SECTION_SHELL_TITLE
MASK
         3        16    0.8333         2
      0.02      0.02      0.02      0.02
*HOURGLASS_TITLE
HG
         1         4      0.05
*PART
EDGE
         2         2         2         0         1         0         0         1
*PART
MASK
         3         3         3         0         0         0         0         3
*PART_COMPOSITE_TSHELL
BOARD 1
         1         5  0.833300                             1                   0
         1 3.000E-01       0.0         1         2 1.000E-01       0.0         1
         1 6.000E-01       0.0         1
*NODE
       1               0               0               0
       2               4               0               0
       3               4               2               0
       4               0               2               0
       5               0               0               1
       6               4               0               1
       7               4               2               1
       8               0               2               1
       9               5               0               0
      10               5               0               1
*ELEMENT_TSHELL
       1       1       1       2       3       4       5       6       7       8
*ELEMENT_SOLID
       2       2       2       9       3       3       6      10       7       7
*ELEMENT_SHELL
       3       3       5       6       7       8
*SET_NODE_LIST_TITLE
edge
         1
         1         2         9
*SET_PART_LIST_TITLE
all
         2
         1         2         3
*SET_SEGMENT_TITLE
top
         3
         5         6         7         8
*END
