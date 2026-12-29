"""충실도 성적표(audit/fidelity.md) 51절: 싸움 밖의 규칙을 2020년 10.24 영상과 견준다(확인 1~4, 16).

영상의 싸움 시작 화면에서 눈으로 읽은 값(체력, 레벨과 경험치, 연승 표시, 작은 지도의 짝)을 적어 두고 규칙대로인지 센다. 자리 번호는
다른 작업의 영상 검증과 같다. 플레이어는 글자로만 적는다(M = 방송하는 사람, g = 유령). 자리 22와 23은 도구를 만들며 먼저 봐서 뺐다.

    PYTHONPATH=<시뮬레이터 폴더>;. python -m audit.real_check            (확인 1~4, 16)
    PYTHONPATH=<시뮬레이터 폴더>;. python -m audit.real_check 10000      (다시 만나는 간격을 시뮬레이터의 짝짓기 10,000번과, 영상의 피해를
                                                                       시뮬레이터의 피해 함수와 견주기까지. 피해는 52절에서 고친 시뮬레이터부터)
"""
import collections
import itertools
import random
import statistics
import sys

# 싸움 시작 화면의 여덟 명 체력
HEALTH = {
    1: "3-1 A100 B98 C92 D88 E84 M84 F74 G74|3-2 A94 B94 D88 C84 E84 M78 F74 G66|3-3 A88 D88 B84 E84 C74 F74 M68 G66|"
        "3-5 A88 D88 E84 C74 B72 F66 M64 G58",
    2: "3-2 M100 A90 B90 C86 D84 E76 F74 G66|3-3 M100 B90 D84 A82 C78 E76 F64 G56|3-6 M100 B78 C78 E76 D68 A68 F52 G48|"
        "4-1 M100 B78 C78 E70 A68 D60 G45 F42|4-2 M100 C78 E70 B64 A63 D49 G45 F37|5-1 M87 E70 B57 C46 A35 F28 G13 D11|"
        "5-2 M76 E63 B57 C46 A35 F28 G0 D0",
    3: "3-2 M100 A94 B92 C90 D90 E78 F74 G72|3-3 M100 B92 D90 A86 C80 E74 F74 G68|4-6 M100 B92 D60 F53 C48 G17 A11 E11|"
        "5-1 M100 B83 D60 F53 C37 G17 A2 E0",
    4: "2-6 A100 B96 M94 C94 D92 E86 F84 G70|3-1 A100 M94 C94 B92 D86 F84 E84 G56|3-2 A100 M94 C90 D86 F84 B82 E76 G44|"
        "3-3 A100 D86 M84 F84 B82 C80 E66 G32|3-5 A100 D86 F84 B72 M72 C68 E66 G20|3-6 A94 D86 F78 B72 M72 C68 E56 G7|"
        "4-1 A94 F78 D78 M72 B68 C68 E46 G0|4-2 A94 D78 M72 F69 C68 B55 E35 G0|4-3 A94 D78 M72 C63 F56 B41 E24 G0|"
        "4-5 A94 D78 M63 F51 C49 B28 E24 G0|4-6 A80 D78 M63 F42 C34 E24 B21 G0|5-1 D78 A75 M63 F35 E24 B21 C21 G0|"
        "5-2 D78 A75 M63 F35 B14 C10 E9 G0|5-3 A75 D71 M63 F22 C10 B7 E0 G0|5-5 A75 D71 M56 C10 F7 B0 E0 G0|"
        "5-6 A75 D62 M56 F7 C3 B0 E0 G0|6-1 A75 D62 M43 F7 C0 B0 E0 G0|6-2 A75 D41 M25 F7 C0 B0 E0 G0|"
        "6-3 A75 D27 M13 F7 C0 B0 E0 G0|6-5 A75 M13 D5 F0 C0 B0 E0 G0|6-6 A75 M13 D0 F0 C0 B0 E0 G0|7-1 A61 M13 D0 F0 C0 B0 E0 G0|"
        "7-2 A33 M13 D0 F0 C0 B0 E0 G0|7-3 A16 M13 D0 F0 C0 B0 E0 G0",
    6: "5-5 M55 A55 B31 C16 D12 E10 F0 G0|5-6 A55 M39 B15 D12 E10 C0 F0 G0",
    8: "3-1 A98 B96 C92 M90 D88 E86 F80 G70|3-2 A98 B96 C92 E86 M80 D78 F72 G66|4-6 A77 F68 C59 M48 B47 G44 D38 E0|"
        "5-1 A70 F68 C59 M48 G44 B40 D25 E0",
    9: "3-1 A100 B100 M88 C86 D82 E80 F76 G76|3-2 A100 B100 M84 D82 C80 E76 G76 F63|3-3 A100 B100 D82 C80 M76 G66 E64 F59|"
        "4-3 A95 B79 C64 F54 G46 E44 D43 M39|4-5 A90 B72 C64 E44 D43 F40 M39 G39|4-6 A90 B72 C64 M39 F35 E31 D30 G28|"
        "5-3 A75 B56 C40 M39 D23 F15 G15 E0|5-5 A64 B47 M39 C25 D23 F15 G15 E0",
    12: "3-1 M100 A94 B92 C90 D88 E80 F80 G78|3-2 M100 A94 D88 B80 C80 E80 F74 G70|3-5 M100 D88 A84 F74 B68 E64 C64 G60|"
        "3-6 M100 D88 A74 F66 E64 C64 B58 G50|4-1 M94 D88 A74 E64 B58 F58 C52 G40|4-2 M94 D79 A65 E59 B58 F58 C52 G31|"
        "4-3 M94 D79 A60 E59 B45 F44 C39 G31",
    13: "3-2 A100 B94 C90 D86 E76 M72 F72 G66|3-3 A100 C86 D86 B81 E76 M72 F64 G58|3-5 A88 D86 C86 B75 M72 E66 G58 F58|"
        "3-6 D86 C86 A80 M64 B62 G58 F58 E54",
    16: "3-3 B94 A94 C88 D84 E80 M80 F52 G52|3-5 A90 C88 B88 D84 M80 E76 G52 F42|4-5 A84 D66 C65 M47 G41 F25 E20 B0|"
        "4-6 A79 C65 D55 M47 G41 F25 E9 B0|5-1 A79 C65 D44 G41 M40 F20 E9 B0",
    17: "4-2 A90 B81 C71 M67 D62 E53 F28 G9|4-3 A90 B81 M67 C60 D51 E40 F28 G0|6-1 M67 B34 C14 D0 E0 F0 A0 G0|"
        "6-2 M67 B22 C0 D0 E0 F0 A0 G0|6-3 M67 B2 C0 D0 E0 F0 A0 G0",
    18: "3-1 A100 B100 C84 D84 E80 M78 F78 G74|3-2 B100 A94 D84 F78 C76 G74 E70 M68|3-3 B92 A86 D84 F78 C76 E70 G66 M55|"
        "3-5 A86 B84 F78 C76 D74 E70 G54 M51|3-6 A78 F78 D74 B72 E70 C68 M51 G50|4-2 A78 E70 C64 F63 D60 B60 G45 M29|"
        "4-3 A78 C64 F63 E59 D55 B51 G45 M24|5-1 F63 C59 A58 B40 E30 D30 G24 M19|5-2 C59 A51 F47 B40 E30 M19 D14 G8|"
        "5-3 A51 C50 B40 F34 M19 E17 D14 G0",
    19: "2-6 A100 B96 C92 D88 E88 M88 F84 G84|3-1 A100 B96 C92 M88 E86 D80 F78 G74|3-2 B96 A92 M88 C86 E82 F78 D76 G74|"
        "3-3 B92 A92 M88 C86 D76 E72 F70 G70|3-5 B92 A89 M88 C86 E72 D66 G60 F57|3-6 B92 M88 C86 A83 E72 D54 G52 F51|"
        "4-1 M88 C86 B84 A73 E72 D54 G42 F41|4-2 C86 B84 M83 A66 E63 G42 F41 D40|4-3 B84 M74 C73 A66 E63 G42 F28 D25|"
        "4-5 C73 B73 E63 M63 A55 G42 F28 D9|4-6 C73 E63 B59 M56 A55 G31 F28 D0|5-1 C73 E63 M56 B46 A40 F28 G27 D0|"
        "5-2 C73 E54 M47 B46 G27 A24 F15 D0|5-3 C73 E38 M34 B33 G27 A24 F15 D0|5-5 C73 M34 G27 E23 B22 A11 F0 D0|"
        "5-6 C73 M34 B22 G14 E12 A0 F0 D0|6-1 C58 M34 B22 G3 E0 A0 F0 D0|6-2 C44 M34 B3 G3 E0 A0 F0 D0",
    20: "3-1 A98 M96 B94 C94 D86 E80 F76 G74|3-2 A98 M96 C86 B82 D76 F76 G74 E70|3-3 M96 A94 C86 F76 G74 D72 B70 E64|"
        "3-5 M96 A94 C86 F72 G70 E64 D64 B60|3-6 M96 A86 C86 G70 F64 D64 E56 B48|4-1 M96 C86 A76 D64 G62 F60 B48 E46|"
        "4-2 M89 C86 D64 A62 F60 G49 E46 B35|4-3 C86 M80 D64 A49 G49 F46 E46 B22|4-5 C86 M80 D53 G49 E46 A36 B8 F0|"
        "4-6 C86 M80 D53 G49 E33 A25 B0 F0|5-1 C86 M80 D53 G36 E24 A14 B0 F0|5-2 C86 M80 D53 G20 E11 A0 B0 F0|"
        "5-3 C75 M65 D53 G11 E11 A0 B0 F0|5-5 C66 M65 D44 E11 G11 A0 B0 F0|5-6 C66 M65 D37 E11 G0 A0 B0 F0|"
        "6-1 C66 M49 D37 E0 G0 A0 B0 F0|6-2 C66 M49 D23 E0 G0 A0 B0 F0|6-3 C66 M30 D23 E0 G0 A0 B0 F0",
    21: "2-3 A100 B100 C100 D100 M96 E92 F88 G88|2-5 B100 C100 D100 A96 E92 M88 G84 F84|2-6 B100 D96 A96 C94 M88 F84 E82 G82|"
        "3-2 B96 A96 D96 C84 M82 F76 E74 G66|3-3 A96 B96 D96 M82 C80 F66 E66 G58|3-5 B96 D96 A84 M78 C68 F66 G58 E54|"
        "3-6 D96 B88 A80 M78 F66 C60 G58 E44|4-1 D96 B88 M78 A70 F60 C60 G46 E32|4-2 D96 B79 M78 C60 F49 G46 E25 A0|"
        "4-3 D96 B79 M78 C51 F49 G35 E16 A0|4-5 D96 M78 B66 F49 C46 G35 E0 A0|4-6 D83 M78 B66 C46 F42 G26 E0 A0|"
        "5-1 D83 M78 B55 C39 F37 G26 E0 A0|5-2 M78 D72 B39 F37 C26 G26 E0 A0|5-3 M78 D63 B28 G26 C26 F22 E0 A0|"
        "5-5 M78 D63 C26 B15 F11 G9 E0 A0|5-6 M78 D63 C15 G9 F4 B0 E0 A0|6-1 M78 D48 C15 F4 G0 B0 E0 A0",
    24: "2-1 C100 A100 M100 D100 E100 F100 G100 H100|2-2 A100 E100 G100 H100 C98 M98 D94 F94|"
        "2-3 A100 G100 H100 M98 E96 C92 D92 F88|2-5 A100 M94 G94 H94 C92 D92 E90 F88|2-6 A100 M94 C92 D92 G90 E88 H86 F80|"
        "3-1 A99 M94 D92 C88 E88 H82 F80 G80|3-2 A99 D92 C88 E88 M84 H72 F72 G68|3-3 A99 D88 C88 E84 M84 G68 F59 H59|"
        "3-5 A99 C88 D88 M84 E72 G60 F51 H49|3-6 A91 M84 C80 D78 E72 G60 F51 H37|4-1 M84 A79 D78 C74 E72 G54 F51 H27|"
        "4-2 A79 D78 M73 C67 E65 F51 G47 H27|4-3 A79 D78 E65 C60 M59 F46 G40 H27|4-5 D78 A68 C60 E60 M52 F46 G29 H27|"
        "4-6 D71 C60 A59 M52 E47 F41 H27 G22|4-7 D58 M52 C51 A48 E47 F41 H22 G22|5-1 D58 M52 C51 A48 E47 F41 G22 H22|"
        "5-2 D58 M52 F41 C38 A37 E34 H22 G11|5-3 D58 M37 E34 C31 F28 A22 H22 G11|5-5 D58 F28 C24 M24 A22 E18 G11 H7|"
        "5-6 D41 F28 A22 C15 M11 G11 H7 E1|6-1 D30 A22 F13 M11 G11 H7 C6 E0|6-2 D30 A22 M11 G11 H0 C0 F0 E0|"
        "6-3 A22 D16 M11 G1 H0 C0 F0 E0|6-5 D16 A12 M11 G0 H0 C0 F0 E0",
    25: "2-1 M100 D100 E100 H100 A100 G100 C100 F100|2-2 M100 D100 A100 C100 E98 G96 F94 H92|"
        "2-3 M100 A100 C100 E96 D94 G94 F94 H86|2-5 A100 C100 E96 F94 M92 D92 G86 H80|2-6 A100 C100 M92 D92 E90 F90 G76 H72|"
        "3-1 A100 C100 D92 E90 F84 M82 G72 H68|3-2 A100 C100 D88 M82 E78 F74 G72 H58|3-3 C100 A90 D88 M78 F74 G72 E68 H46|"
        "3-5 C100 A90 D80 M78 F74 G64 E58 H40|3-6 C100 A86 M78 F74 D70 G60 E58 H32|3-7 C100 A78 M78 F74 D64 G60 E55 H19|"
        "4-1 C100 M78 A78 F74 D64 G60 E55 H19|4-2 C96 M78 F74 A67 D57 G55 E55 H19|4-3 C96 M78 F74 A56 E50 G50 D48 H19|"
        "4-5 C85 M78 F74 G50 A47 E45 D43 H19|5-2 C70 M69 F69 E38 D36 A25 G22 H0|5-3 C70 F58 M56 E38 D36 A25 G5 H0|"
        "5-5 C61 M56 F43 E38 A25 D19 G5 H0|5-6 M56 C52 F43 E29 A25 D19 G0 H0|6-1 M47 C34 F32 E29 A25 D19 G0 H0|"
        "6-2 M37 F32 E29 A25 C15 D3 G0 H0|6-3 M37 F32 A25 E17 C0 D0 G0 H0|6-5 M37 F32 A11 E3 C0 D0 G0 H0|"
        "6-6 F32 M15 E3 A0 C0 D0 G0 H0",
}
# 방송하는 사람의 「레벨.경험치」와 연승(+)·연패(-). m = 최고 레벨, ? = 가려짐
HUD = {
    1: "3-1 5.6 -3|3-2 6.0 -4|3-3 6.2 -5|3-5 6.12 -6|4-1 7.2 -8|4-5 8.4 +1|5-3 8.22 +1|5-6 8.26 +3|6-1 8.30 +4",
    2: "3-2 6.0 +6|3-3 6.2 +7|3-6 7.2 +9|4-1 7.6 +10|4-2 7.16 +11|4-5 7.52 -1|5-1 8.18 +2|5-2 8.20 -1|5-3 8.22 -2|5-5 8.24 -3",
    3: "3-2 5.0 +6|3-3 5.2 +7|4-6 7.2 +14|5-1 7.6 ?|5-5 7.12 -2",
    4: "2-6 4.4 +2|3-1 4.8 +3|3-2 5.0 +4|3-3 5.2 -1|3-5 5.4 -2|3-6 6.2 +1|4-1 6.6 +2|4-2 6.8 +3|4-3 7.2 +4|4-5 7.4 -1|4-6 7.6 +1|"
        "5-1 8.2 +2|5-2 ? +3|5-3 8.6 +4|5-5 8.8 -1|5-6 8.10 +1|6-1 m -1|6-2 m -2|6-3 m -3|6-5 m +1|6-6 m +2|7-1 m +3|7-2 m +4|"
        "7-3 m +5",
    6: "4-1 7.2 +1|5-1 8.6 +6|5-5 m +1|5-6 m -1",
    8: "3-1 4.8 -3|3-2 5.0 -4|4-1 5.10 +2|4-6 7.6 +2|5-1 7.10 +3|5-5 7.44 +6|6-1 8.26 -1",
    9: "3-1 4.8 +1|3-2 5.0 -1|3-3 5.2 -2|4-3 6.10 +1|4-5 7.0 +2|4-6 7.2 +3|5-3 8.2 +6|5-5 8.4 +7",
    12: "3-1 6.2 +5|3-2 6.4 +6|3-5 6.12 +8|3-6 7.2 +9|4-1 7.14 -1|4-2 8.0 +1|4-3 8.2 +2|4-6 8.6 +4|5-1 8.22 +5",
    13: "2-6 5.2 -3|3-2 6.0 -1|3-3 6.2 +1|3-5 6.4 +2|3-6 6.6 -1",
    15: "3-1 6.6 +2|3-2 6.8 -1|3-3 6.10 +1|4-1 7.6 -3|4-3 7.14 -1|4-5 7.16 +1|5-1 8.6 -1|5-3 8.10 +1|5-5 8.12 -1|5-6 8.14 +1",
    16: "3-3 6.2 -2|3-5 6.8 +1|4-2 7.8 -3|4-5 7.20 +1|4-6 7.34 +2|5-1 8.2 -1|5-3 8.6 +2|5-5 8.8 +3|5-6 8.10 +4",
    17: "3-3 6.6 +7|3-6 7.6 -2|4-3 8.2 +2|5-2 8.68 +6|5-5 m +8|6-1 m +10|6-2 m +11|6-3 m +12",
    18: "3-1 5.2 -5|3-2 5.8 -6|3-3 6.2 -7|3-5 6.20 -8|3-6 6.34 +1|4-2 7.4 -2|4-3 7.6 -3|4-6 7.10 +1|5-1 7.14 +2|5-2 7.16 +3|"
        "5-3 7.18 +4|5-6 7.22 -1",
    19: "2-6 5.2 +2|3-1 5.6 +3|3-2 6.0 +4|3-3 6.2 +5|3-5 6.4 +6|3-6 6.6 +7|4-1 7.2 +8|4-2 7.4 -1|4-3 7.6 -2|4-5 8.0 -3|4-6 8.2 -4|"
        "5-1 8.6 +1|5-2 8.8 -1|5-3 8.10 -2|5-5 8.12 ?|5-6 8.14 +2|6-1 8.18 +3|6-2 8.20 +4",
    20: "3-1 5.6 +4|3-2 5.8 +5|3-3 5.10 +6|3-5 5.12 +7|3-6 6.2 +8|4-1 6.6 +9|4-2 6.8 -1|4-3 6.10 -2|4-5 6.12 +1|4-6 6.14 +2|"
        "5-1 6.18 +3|5-2 6.20 +4|5-3 7.2 -1|5-5 7.4 +1|5-6 7.6 +2|6-1 7.10 -1|6-2 7.12 +1|6-3 7.14 -1",
    21: "2-3 4.0 -2|2-5 4.2 -3|2-6 4.4 +1|3-2 5.0 +1|3-3 5.6 +2|3-5 6.4 -1|3-6 6.14 +1|4-1 7.2 +2|4-2 7.4 +3|4-3 7.6 +4|"
        "4-5 7.8 +5|4-6 7.10 +6|5-1 7.14 +7|5-2 7.16 +8|5-3 8.2 +9|5-5 8.4 +10|5-6 8.6 +11|6-1 8.10 +12|6-3 8.14 +14",
    24: "2-1 4.0 +0|2-2 4.2 -1|2-3 4.4 +1|2-5 5.0 -1|2-6 5.2 +1|3-1 5.6 +2|3-2 6.0 -1|3-3 6.2 +1|3-5 6.4 +2|3-6 6.6 +3|"
        "4-1 6.10 +4|4-2 6.16 -1|4-3 7.2 -2|4-5 7.4 -3|4-6 7.6 +1|4-7 7.8 +2|5-1 7.10 +2|5-2 7.16 +3|5-3 7.30 -1|5-5 8.0 -2|"
        "5-6 8.2 -3|6-1 8.6 +1|6-2 8.8 +2|6-3 8.10 +3|6-5 8.12 +4",
    25: "2-1 3.2 +0|2-2 3.4 +1|2-3 4.0 +2|2-5 4.2 -1|2-6 4.4 +1|3-1 5.2 -1|3-2 6.0 +1|3-3 6.2 -1|3-5 6.4 +1|3-6 6.6 +2|"
        "3-7 6.16 +3|4-1 7.2 +3|4-2 7.4 +4|4-3 7.6 +5|4-5 7.8 +6|4-6 7.10 +7|5-1 7.14 +8|5-2 7.24 -1|5-3 7.38 -2|5-5 8.0 +1|"
        "5-6 8.2 +2|6-1 8.6 -1|6-2 8.8 -2|6-3 8.22 +1|6-5 8.40 +2|6-6 m -1",
}
# 작은 지도에서 읽은 짝
PAIRS = {
    1: "3-1 EM DA BC FG|3-2 AE MF DB GC|3-3 MC EF DG BA|3-5 CA EG DM BF|4-1 EM DA BC GF|4-5 EA MC FB GD|5-3 EA DB GM|5-6 MA Eg DG",
    2: "3-2 GE AB FD CM|3-3 BC GF DE AM|3-6 AD MG FB CE|4-1 BE GA MF CD|4-2 GB DM EA FC|4-5 GF AM ED CB|5-1 AG EB FM CD|"
        "5-2 BM AC EF",
    3: "3-2 MA EF GD CB|3-3 MG EB FA DC|4-6 ME AG FC DB|5-1 GF Cg BM DA|5-5 GB FM DC",
    18: "3-1 CG DA MB FE|3-2 CB DG AF EM|3-3 BA DF MC EG|3-5 BF DC MG AE|3-6 DM FG AC EB|4-2 DA FM GB EC|4-3 BA DF MC EG|"
        "4-6 CA BD FE GM|5-1 DM FB GC EA|5-2 CD BE FM GA|5-3 CM Bg DE AF|5-6 BF DC MA",
    20: "3-1 CM DG AE BF|3-2 BM CD EF AG|3-3 MD AF BC GE|3-5 MA ED FC GB|3-6 MF CG DA BE|4-1 ME CA DG BF|4-2 CM AG FE BD|"
        "4-3 MB CD AE GF|4-5 Dg EC AM GB|4-6 CA ED GM|5-1 DA EM GC|5-2 MD Cg EG|5-3 CM ED Gg|5-5 MG DC Eg|5-6 MD EC|6-1 Mg DC|"
        "6-2 MC Dg|6-3 MD Cg",
    21: "2-3 GE MB FD AC|2-5 GM EB FC DA|2-6 ED FG AM BC|3-2 EA DG BF CM|3-3 GC EF DM AB|3-5 EG AF BM CD|3-6 GM DA BE CF|"
        "4-1 GB MA FD CE|4-2 GD MC FE Bg|4-3 Gg ME DC BF|4-6 MC DF BG|5-1 GC MD FB|5-2 GD MF CB|5-3 MG BD CF|5-5 FG BM CD|"
        "5-6 GC Mg FD|6-1 MD FC",
}
# 셋 남은 라운드에 유령과 싸운 사람의 체력 등수(자리, 라운드)
THREE = {(4, '6-5'): 2, (17, '6-1'): 2, (20, '6-1'): 2, (20, '6-2'): 3, (20, '6-3'): 1, (24, '6-5'): 1, (25, '6-6'): 2}
# 방송하는 사람이 진 싸움: 자리 라운드 남은적유닛(+G 갈리오, +Z 즈롯의 구조물이 살아 있음) 깎인체력
LOST = ('1 3-2 4+G 10|1 3-3 1 4|2 5-1 3 11|4 5-6 4+Z 13|4 6-1 5 18|8 3-1 4+G 10|9 3-2 3 8|12 3-6 2+G 6|18 3-1 4 10|18 3-3 1 4|'
        '18 4-2 1 5|19 4-3 4 11|20 4-1 2 7|20 5-2 5 15|21 2-3 4 8|21 3-3 1 4|24 2-1 1 2|24 2-3 2 4|24 3-1 4 10|24 4-1 4+G 11|'
        '24 4-2 6+Z 14|24 4-3 2 7|24 5-2 5 15|24 5-3 4 13|24 5-5 4 13|25 2-3 4 8|25 2-6 5 10|25 3-2 1 4|25 5-2 4 13|25 6-1 1 10|25 6-5 9 22')

# 확인 16. 대장군이 켜진 편의 대장군 유닛마다 시작 체력의 눈금에서 어림한 이긴 수와 오차(유닛과 별:수:오차). 앞의 넷은 자리, 라운드, 편,
# 시뮬레이터가 넣을 연승이다(0 = 바로 앞 플레이어 싸움을 짐, 많아야 5, ? = 상대가 누구인지 몰라 판정에서 뺌). 체력은 다른 작업이 읽었다
WARLORD = ('1 - 상대 ? nidalee2:5.7:0.8|1 3-2 M 0 garen1:5.0:0.5 vi1:0.0:0.5 nidalee1:1.6:0.5|'
           '1 3-3 M 0 garen1:5.0:0.5 nidalee1:0.8:0.5 vi1:0.0:0.5|'
           '1 - 상대 ? xinzhao1:2.1:0.3 teemo2:5.4:0.4 katarina1:3.3:0.3 garen2:6.4:0.4|4 - 상대 ? garen2:7.0:1.0|'
           '4 - 상대 ? xinzhao2:5.8:0.9 garen2:8.0:1.0|9 - 상대 ? garen2:3.5:0.8|12 3-1 M 5 katarina1:3.8:0.6|12 3-2 M 5 katarina1:5.8:0.6|'
           '16 - 상대 ? nidalee2:6.5:0.8 vi1:1.0:0.5 jarvaniv1:5.5:0.5 xinzhao2:5.8:0.9|'
           '16 - 상대 ? nidalee3:6.9:1.3 vi2:5.5:0.9 jarvaniv2:7.0:0.8 garen3:6.8:1.3 xinzhao2:5.8:0.9|'
           '16 - 상대 ? katarina1:2.0:0.3 nidalee3:4.5:0.6 garen3:4.8:0.6 xinzhao2:5.8:0.5|16 - 상대 ? jarvaniv3:5.1:0.7|'
           '18 4-3 상대 1.5 xinzhao1:2.1:0.3|19 - 상대 ? xinzhao1:1.4:0.6|19 - 상대 ? garen2:5.3:0.4 jinx1:5.3:0.4 jarvaniv2:6.6:0.4|'
           '19 - 상대 ? katarina2:5.1:0.4 xinzhao1:2.2:0.4|20 3-2 상대 0 garen1:0.7:0.5|20 3-3 상대 0 garen2:4.3:0.4 vi2:0.0:0.5|'
           '20 3-6 상대 0 jarvaniv2:1.3:0.6 vi2:4.1:0.5 katarina2:0.0:0.4|20 5-2 상대 3 vi3:4.3:0.7|'
           '20 5-6 상대 0 thresh1:3.0:0.4 xinzhao2:5.3:0.6 vi3:5.1:0.7 jarvaniv3:4.4:0.6|20 6-3 상대 1 thresh2:4.4:0.5 vi3:4.3:0.7|'
           '22 2-5 M 3 vi1:-0.6:0.5 nidalee2:4.5:0.7 jarvaniv1:2.0:0.5|'
           '22 - 상대 ? nidalee1:4.7:0.3 katarina2:3.9:0.4 garen2:6.4:0.4 xinzhao1:3.1:0.3|22 - 상대 ? garen2:6.4:0.4 vi2:2.0:0.5|'
           '22 - 상대 ? garen2:6.4:0.4|23 5-3 M 0 katarina3:4.3:1.2 xinzhao1:-0.2:0.5|23 5-5 M 1 katarina3:3.8:1.2 garen2:5.2:0.8|'
           '23 - 상대 ? vi2:6.7:0.9 garen2:0.7:0.8|23 5-6 M 0 katarina3:4.3:1.2 garen2:4.4:0.8 xinzhao1:0.8:0.5|'
           '23 6-2 M 2 katarina3:3.8:1.2 garen2:4.9:0.8 sett1:0.3:0.9|23 - 상대 ? nidalee3:7.0:1.2 xinzhao2:6.9:1.5|'
           '23 6-3 M 0 katarina3:4.3:1.2 garen2:4.4:0.8|23 6-5 M 1 katarina3:3.8:1.2 garen2:4.9:0.8 sett1:3.3:0.9|'
           '23 6-6 M 2 katarina3:4.1:1.2 garen2:4.4:0.8 sett1:2.8:0.9|23 - 상대 ? garen2:5.9:0.8 xinzhao2:8.4:1.5|'
           '24 - 상대 ? katarina2:5.1:0.7 garen1:4.6:0.5|24 - 상대 ? katarina2:3.8:0.4|'
           '24 - 상대 ? pyke2:5.2:0.5 jarvaniv2:6.3:0.4 garen2:6.1:0.6|25 - 상대 ? katarina1:2.6:0.5|25 - 상대 ? nidalee1:5.1:0.5|'
           '25 - 상대 ? katarina1:5.3:0.3 nidalee3:3.9:0.7 vi1:-0.1:0.5|25 - 상대 ? katarina1:5.3:0.3 jarvaniv1:0.6:0.3 vi1:3.7:0.3|'
           '25 - 상대 ? nidalee3:5.7:0.5')
UNIT = [0, 2, 4, 6, 8, 10, 11, 12, 13, 14, 15]          # 남은 유닛 수마다 피해(시뮬레이터 DAMAGE_PER_UNIT)
BASE = {2: 0, 3: 2, 4: 3, 5: 5, 6: 8, 7: 15}            # 스테이지 기본 피해(시뮬레이터 STAGE_DAMAGE)
NEED = {2: 2, 3: 6, 4: 10, 5: 20, 6: 36, 7: 56, 8: 80}  # 레벨을 올리는 경험치(화면의 분모, 시뮬레이터 level_costs)
SKIP = {8: 4, 7: 3, 6: 2, 5: 2, 4: 2}                   # 살아 있는 수마다 다시 안 만나는 최근 상대 수(시뮬레이터)
ROUNDS = [f'{s}-{n}' for s in range(2, 8) for n in range(1, 8)]  # 4는 회전초밥, 7은 크립
FIGHTS = [r for r in ROUNDS if r[-1] not in '47']                 # 사람끼리 싸우는 라운드


def table(text):
    """'2-6 A100 B96|3-1 ...' -> [(라운드, {글자: 체력})]"""
    return [(w[0], {x[0]: int(x[1:]) for x in w[1:]}) for w in (p.split() for p in text.split('|'))]


def damage():
    """확인 1(가): 바로 이어진 두 싸움 사이에 깎인 체력이 「기본 + 유닛 표」인가. 떨어진 사람은 값을 모르니 뺀다."""
    n, plus1, odd = 0, [], []
    for seat, text in HEALTH.items():
        t = table(text)
        for (a, x), (b, y) in zip(t, t[1:]):
            assert x.keys() == y.keys() and all(x[k] >= y[k] for k in x), (seat, a)
            if a not in FIGHTS or b not in FIGHTS[FIGHTS.index(a) + 1:][:1] + [a[0] + '-7']:
                continue
            for k in x:
                if x[k] > y[k] > 0:
                    d, base = x[k] - y[k], BASE[int(a[0])]
                    n += 1
                    if d == base + 1:
                        plus1.append((seat, a, d))
                    elif d - base not in UNIT[1:]:
                        odd.append((seat, a, d))
    return n, plus1, odd


def lost():
    """확인 1(나): (진 싸움 수, 유닛 수로 안 맞는 것, 소환물이 살아 있던 싸움 수, 그 소환물을 한 유닛으로 세면 맞는 것)"""
    rows = [w.split() for w in LOST.split('|')]
    fit = lambda r, more: BASE[int(r[1][0])] + UNIT[int(r[2].split('+')[0]) + more] == int(r[3])
    summon = [r for r in rows if '+' in r[2]]
    return len(rows), [r for r in rows if not fit(r, 0)], len(summon), [r for r in summon if fit(r, 1)]


def damage_in_simulator():
    """확인 1의 진 싸움과 「기본 + 1」을 시뮬레이터의 피해 함수에 넣는다: (진 싸움 수, 어긋난 것), (기본 + 1의 수, 어긋난 것). G는 갈리오,
    Z는 즈롯의 구조물이고, 기본 + 1은 이긴 편에 갈리오만 남은 것으로 본다."""
    import types
    import Simulator.champion as cm
    from Simulator.stats import stage_damage

    def dealt(r, left):
        n, *extra = left.split('+')
        team = ['vi'] * int(n) + [{'G': 'galio', 'Z': 'construct'}[e] for e in extra]
        slot = 3 + 6 * (int(r[0]) - 2) + '123567'.index(r[2])  # 회전초밥을 뺀 번호(3 = 2-1)
        return stage_damage(slot) + cm.unit_damage([types.SimpleNamespace(name=x) for x in team])

    rows, plus1 = [w.split() for w in LOST.split('|')], damage()[1]
    return (len(rows), [r for r in rows if dealt(r[1], r[2]) != int(r[3])]), (len(plus1), [x for x in plus1 if dealt(x[1], '0+G') != x[2]])


def step(s, won):
    return (s + 1 if s > 0 else 1) if won else (s - 1 if s < 0 else -1)


def reach(s, fights, creep_counts):
    """연승 표시 s에서 싸움들(P 사람, C 크립)을 지난 뒤 나올 수 있는 값. 사람끼리의 승패는 모른다고 보고, 크립은 이겼다고 본다."""
    out = {s}
    for f in fights:
        out = {step(v, w) for v in out for w in ((True, False) if f == 'P' else (True,))} if f == 'P' or creep_counts else out
    return out


def exp_and_streak():
    """확인 2와 3: (경험치 이은 짝, 회전초밥을 낀 것, 어긋남, 크립 라운드를 낀 짝, 어긋남, 크립도 승리로 쳐서는 안 나오는 것,
    체력으로 승패를 아는 한 싸움, 어긋남)"""
    xp = carousel = creep = only = single = 0
    bad_xp, bad_creep, bad_single = [], [], []
    for seat, text in HUD.items():
        hp = {r: v['M'] for r, v in table(HEALTH[seat])} if seat in HEALTH else {}
        rows = [p.split() for p in text.split('|')]
        for (a, la, sa), (b, lb, sb) in zip(rows, rows[1:]):
            i, j = ROUNDS.index(a), ROUNDS.index(b)
            phases = sum(r[-1] != '4' for r in ROUNDS[i + 1:j + 1])
            fights = ['C' if r[-1] == '7' else 'P' for r in ROUNDS[i:j] if r[-1] != '4']
            if '.' in la and '.' in lb:
                (l0, x0), (l1, x1) = (map(int, v.split('.')) for v in (la, lb))
                got = sum(NEED[k] for k in range(l0, l1)) + x1 - x0
                xp += 1
                carousel += any(r[-1] == '4' for r in ROUNDS[i + 1:j + 1])
                if got < 2 * phases or (got - 2 * phases) % 4:
                    bad_xp.append((seat, a, b))
            if '?' in (sa, sb):
                continue
            sa, sb = int(sa), int(sb)
            if 'C' in fights:
                creep += 1
                only += sb not in reach(sa, fights, True)
                if sb not in reach(sa, fights, False):
                    bad_creep.append((seat, a, b))
            if fights == ['P'] and a in hp and b in hp:
                single += 1
                if step(sa, hp[a] == hp[b]) != sb:
                    bad_single.append((seat, a, b))
    return xp, carousel, bad_xp, creep, bad_creep, only, single, bad_single


def pairs():
    """{자리: {사람끼리 싸우는 라운드의 차례: (살아 있는 수, [짝])}}"""
    out = {}
    for seat, text in PAIRS.items():
        out[seat] = {}
        for p in text.split('|'):
            r, *ps = p.split()
            who = [c for x in ps for c in x if c != 'g']
            assert len(who) == len(set(who)), (seat, p)
            out[seat][FIGHTS.index(r)] = (len(who), [frozenset(x) for x in ps])
    return out


def rematch(rounds, alive):
    """(가장 가까운 재회 간격들, 최근 상대 안을 확인한 짝×라운드 수, 어긋난 짝)"""
    gaps, checks, bad = [], 0, []
    for i, (n, ps) in rounds.items():
        for p in ps if n == alive else ():
            for k in range(1, SKIP[n] + 1):
                if i - k in rounds:
                    checks += 1
                    if p in rounds[i - k][1]:
                        bad.append((FIGHTS[i], k))
            gaps += [k for k in range(1, i + 1) if i - k in rounds and p in rounds[i - k][1]][:1]
    return gaps, checks, bad


def warlord():
    """(졌는데도 남은 이긴 수의 평균, 싸움 사이로 낸 오차, 싸움 수), (한 편 안의 두 유닛 쌍, 3 오차 넘게 다른 쌍)"""
    lost, apart, n = [], 0, 0
    for row in WARLORD.split('|'):
        units = [tuple(map(float, u.split(':')[1:])) for u in row.split()[4:]]
        if row.split()[3] == '0':
            w = sum(1 / e ** 2 for _, e in units)
            lost.append((sum(x / e ** 2 for x, e in units) / w, w))
        for (x, e), (y, f) in itertools.combinations(units, 2):
            n, apart = n + 1, apart + (abs(x - y) > 3 * (e * e + f * f) ** .5)
    mean = sum(m * w for m, w in lost) / sum(w for _, w in lost)
    return (mean, statistics.stdev(m for m, _ in lost) / len(lost) ** .5, len(lost)), (n, apart)


def against_simulator(real, times):
    """여덟 명일 때의 재회 간격(5, 6, 7 이상)을 시뮬레이터의 짝짓기로 영상과 같은 라운드만 본 것과 견준 p."""
    import numpy as np
    from Simulator.game_round import Game_Round

    class Player:
        health = 100

    def count(games):
        c = collections.Counter(min(g, 7) for rounds in games for g in rematch(rounds, 8)[0])
        return [c[5], c[6], c[7]]

    def play(rounds):
        n8 = max(i for i, (n, _) in rounds.items() if n == 8) + 1  # 여덟 명인 라운드까지만 있으면 된다
        g = Game_Round.__new__(Game_Round)
        g.PLAYERS, g.recent_opponents, g.ghost_opponents, out = {i: Player() for i in range(8)}, collections.defaultdict(list), [], {}
        for i in range(n8):
            g.decide_player_combat()
            out[i] = (8, [frozenset(m) for m in g.matchups])
        return {i: out[i] for i in rounds if i < n8}

    random.seed(5)
    sim = np.array([count(play(r) for r in real.values()) for _ in range(times)])
    mean, inv = sim.mean(0), np.linalg.pinv(np.cov(sim.T))
    far = [(x - mean) @ inv @ (x - mean) for x in np.vstack([sim, count(real.values())])]
    return count(real.values()), mean.round(1), float(np.mean([d >= far[-1] for d in far[:-1]]))


if __name__ == '__main__':
    n, plus1, odd = damage()
    print(f'1 깎인 값 {n}개: 표대로 {n - len(plus1) - len(odd)}, 기본 + 1 {plus1}, 그 밖 {odd}')
    print('1 진 싸움 {}: 유닛 수로 안 맞는 것 {}, 소환물이 살아 있던 {} 가운데 소환물을 세면 맞는 것 {}'.format(*lost()))
    xp, carousel, bad_xp, creep, bad_creep, only, single, bad_single = exp_and_streak()
    print(f'2 경험치 {xp}쌍(회전초밥을 낀 것 {carousel}) 어긋남 {bad_xp}')
    print(f'3 크립 라운드를 낀 연승 {creep}쌍 어긋남 {bad_creep}, 크립도 승리로 치면 안 나오는 것 {only}; 바로 이어진 한 싸움 {single} 어긋남 {bad_single}')
    P = pairs()
    for alive in SKIP:
        got = [rematch(r, alive) for r in P.values()]
        print(f'4 {alive}명: 짝 {sum(len(ps) for r in P.values() for n, ps in r.values() if n == alive)}, 확인 {sum(g[1] for g in got)}, '
              f'어긋남 {sum((g[2] for g in got), [])}, 재회 간격 {sorted(collections.Counter(k for g in got for k in g[0]).items())}')
    print('4 셋 남은 라운드에 유령과 싸운 사람의 체력 등수', sorted(collections.Counter(THREE.values()).items()))
    (left, err, fights), (n, apart) = warlord()
    print(f'16 바로 앞 싸움을 진 대장군 {fights}편에 남은 이긴 수 {left:.1f} ± {err:.1f}(고치기 전 시뮬레이터 0), 한 편 안에서 3 오차 넘게 다른 쌍 {apart}/{n}')
    if sys.argv[1:]:
        print('4 재회 간격 5 · 6 · 7+ (영상, 시뮬레이터 평균, p)', *against_simulator(P, int(sys.argv[1])))
        (n, bad), (m, wrong) = damage_in_simulator()
        print(f'1 영상의 피해를 시뮬레이터에 넣으면: 진 싸움 {n} 어긋남 {bad}, 기본 + 1 {m} 어긋남 {wrong}')
