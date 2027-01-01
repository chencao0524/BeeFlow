"""Story-specific print inks for controlled comparisons in 9:16 video."""
import os
INKS=[
'2c210e fff8e6 ffc441 e7512a 166352 103a37 77edd7 ffecc1 40785d ffb04d fd8754 174843 20514b fbeaaf f3cd74',
'0c294a f9fcff ffb568 fe5a28 105090 16345e 88e2ff d9f6ff 317cb3 ff9e38 e37645 204471 204572 cfebff aed6ff',
'0b2f2a fffbdc ddf947 ff6842 14814b 034639 71e7be fff799 0d7565 f9b53d fa8c71 08503d 06604e ddfcb7 b7e983',
'041639 f8fbff caff3e f64751 184bdd 061955 6cd7ff d3e8ff 425cf9 fffc54 fe4d4c 132772 122770 e6f3ff b0c8e1',
'10292e f4fff4 73ffd2 f36a20 11856e 082526 ffaf62 cdfce3 5b74b8 ffb073 fc633c 103332 153b39 c6f9dc acddbf',
'241538 fff1e4 ffaa3e fc5d40 713cca 2b1351 d2b1ff ffc287 8863f4 ff9522 fc774c 361966 3b2266 ffe3bf f3bf7f',
'122a49 f6fdff a7f7ff ce4857 19758f 133854 fce3bd d4f5fa 5394bb f9ce9e ff988b 1e4562 1c415d dbf0fb bbd8ec',
'3b151f fff4ec ffcb87 cf224b a32e4a 5e1738 ffa99e ffdbc6 96536d ffc58c f24978 6a1e41 6e2242 ffdfcd f5b9a5',
'310c18 fff1d9 ffda91 d72741 a61233 4a0a21 fda397 f6d4c0 86132a ebaa4f cf2645 591430 5e1227 ffedcc f5d7b0']
def palette(k):return tuple('#'+s for s in INKS[k-1].split())
K=int(os.environ['PALETTE'])
INK,PAPER,LIME,RED,ELECTRIC,NAVY,CYAN,SODA,GRAPE,GOLD,MAG,GRID,DRAW,DAY,LINE=palette(K)
WHITE='#ffffff'
