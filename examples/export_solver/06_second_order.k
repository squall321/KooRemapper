$ 06_second_order - example deck for export_solver. Units: mm, t, s, N, MPa
$ Implicit static. 20-node hexahedra, 10-node tetrahedra and 8-node shells; -10 MPa pull on the end face of the two solid parts (Poisson 0).
*KEYWORD
*TITLE
06_second_order
*NODE
       1               0               0               0
       2              10               0               0
       3              10              10               0
       4               0              10               0
       5               0               0              10
       6              10               0              10
       7              10              10              10
       8               0              10              10
       9               5               0               0
      10              10               5               0
      11               5              10               0
      12               0               5               0
      13               5               0              10
      14              10               5              10
      15               5              10              10
      16               0               5              10
      17               0               0               5
      18              10               0               5
      19              10              10               5
      20               0              10               5
      21              20               0               0
      22              20              10               0
      23              20               0              10
      24              20              10              10
      25              15               0               0
      26              20               5               0
      27              15              10               0
      28              15               0              10
      29              20               5              10
      30              15              10              10
      31              20               0               5
      32              20              10               5
      33               0              20               0
      34              10              20               0
      35              10              30               0
      36               0              30               0
      37               0              20              10
      38              10              20              10
      39              10              30              10
      40               0              30              10
      41               5              20               0
      42              10              25               0
      43               5              25               0
      44              10              25               5
      45              10              30               5
      46               5              25               5
      47               5              30               0
      48               0              25               0
      49               5              30               5
      50               0              30               5
      51               0              25               5
      52               5              30              10
      53               0              25              10
      54               0              20               5
      55               5              25              10
      56               5              20              10
      57               5              20               5
      58              10              25              10
      59              10              20               5
      60               0              40               0
      61              10              40               0
      62              10              50               0
      63               0              50               0
      64               5              40               0
      65              10              45               0
      66               5              50               0
      67               0              45               0
      68              20              40               0
      69              20              50               0
      70              15              40               0
      71              20              45               0
      72              15              50               0
*ELEMENT_SOLID
       3       2
      33      34      35      39      41      42      43      44      45      46
       4       2
      33      35      36      39      43      47      48      45      49      46
       5       2
      33      36      40      39      48      50      51      49      52      46
       6       2
      33      40      37      39      51      53      54      52      55      46
       7       2
      33      37      38      39      54      56      57      55      58      46
       8       2
      33      38      34      39      57      59      41      58      44      46
*ELEMENT_SOLID_H20
       1       1
       1       2       3       4       5       6       7       8       9      10
      11      12      13      14      15      16      17      18      19      20
       2       1
       2      21      22       3       6      23      24       7      25      26
      27      10      28      29      30      14      18      31      32      19
*ELEMENT_SHELL
       9       3      60      61      62      63      64      65      66      67
      10       3      61      68      69      62      70      71      72      65
*PART
HEX20
         1         1         1
*PART
TET10
         2         2         2
*PART
QUAD8
         3         3         3
*SECTION_SOLID
         1        23
*SECTION_SOLID
         2        16
*SECTION_SHELL
         3        23         1         5
         1         1         1         1
*MAT_ELASTIC
         1  7.85e-09    210000         0
*MAT_ELASTIC
         2  7.85e-09    210000         0
*MAT_ELASTIC
         3  7.85e-09    210000         0
*SET_NODE_LIST
         1
         1         4         5         8        12        16        17        20
        33        36        37        40        48        50        51        53
        54
*BOUNDARY_SPC_SET
         1         0         1         1         1
*SET_NODE_LIST
         2
        60        63        67
*BOUNDARY_SPC_SET
         2         0         1         1         1         1         1         1
*SET_SEGMENT
         1
        34        35        39        39
        38        34        39        39
        21        22        24        23
*LOAD_SEGMENT_SET
         1         1       -10
*DEFINE_CURVE
         1
                   0                   0
                   1                   1
*CONTROL_TERMINATION
         1
*CONTROL_IMPLICIT_GENERAL
         1       0.1
*END
