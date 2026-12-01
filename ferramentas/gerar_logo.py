"""Gera a logo e os ícones do BuscaPreco (sem arquivo de imagem no Git que não saia daqui).

Saída em recursos/:
  logo.png (512), logo-64.png        cabeçalho do assistente, README
  icone.ico (16..256)                executáveis, barra de tarefas, instalador
  bandeja-ok.png / bandeja-erro.png  ícone da bandeja (com bolinha verde ou vermelha)
  instalador-grande.bmp (164x314) / instalador-pequeno.bmp (55x55)   telas do Inno Setup

Desenho: quadrado arredondado azul (#0A7CCB) com uma etiqueta de preço branca; na etiqueta, código de barras e a
linha de leitura. Nos tamanhos pequenos (até 24 px) some o código de barras e fica só a etiqueta com o furo.
Uso: python ferramentas/gerar_logo.py
"""

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

AZUL = (10, 124, 203)
AZUL_ESCURO = (7, 88, 150)
BRANCO = (255, 255, 255)
VERMELHO = (230, 57, 70)
VERDE = (34, 197, 94)
SAIDA = Path(__file__).resolve().parent.parent / "recursos"


def girar(pontos, angulo, centro):
    cx, cy = centro
    c, s = math.cos(math.radians(angulo)), math.sin(math.radians(angulo))
    return [(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c) for x, y in pontos]


def desenhar(tamanho: int, detalhe: bool = True) -> Image.Image:
    """Desenha em 8x e reduz (bordas suaves em qualquer tamanho)."""
    escala = 8
    n = tamanho * escala
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))

    # fundo: quadrado arredondado com degradê vertical
    fundo = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(fundo)
    for y in range(n):
        t = y / n
        cor = tuple(int(AZUL[i] + (AZUL_ESCURO[i] - AZUL[i]) * t * 0.9) for i in range(3))
        d.line([(0, y), (n, y)], fill=cor + (255,))
    mascara = Image.new("L", (n, n), 0)
    margem = int(n * 0.03)
    ImageDraw.Draw(mascara).rounded_rectangle([margem, margem, n - margem, n - margem], radius=int(n * 0.22), fill=255)
    img.paste(fundo, (0, 0), mascara)

    # etiqueta: retângulo com ponta à esquerda, girada -35°
    camada = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    dc = ImageDraw.Draw(camada)
    cx, cy = n * 0.52, n * 0.50
    larg, alt = n * (0.62 if detalhe else 0.66), n * (0.36 if detalhe else 0.40)
    x0, x1 = cx - larg / 2, cx + larg / 2
    y0, y1 = cy - alt / 2, cy + alt / 2
    ponta = alt * 0.5
    contorno = [(x0, cy), (x0 + ponta, y0), (x1, y0), (x1, y1), (x0 + ponta, y1)]
    angulo = -35
    dc.polygon(girar(contorno, angulo, (cx, cy)), fill=BRANCO + (255,))
    # cantos arredondados na direita: suaviza com um raio pequeno (desenho simples já fica bom após reduzir)
    furo_c = girar([(x0 + ponta * 0.72, cy)], angulo, (cx, cy))[0]
    r = alt * (0.10 if detalhe else 0.13)
    dc.ellipse([furo_c[0] - r, furo_c[1] - r, furo_c[0] + r, furo_c[1] + r], fill=(0, 0, 0, 0))

    if detalhe:
        # código de barras dentro da etiqueta
        bx0, bx1 = x0 + ponta * 1.35, x1 - larg * 0.08
        by0, by1 = y0 + alt * 0.22, y1 - alt * 0.22
        larguras = [2, 1, 1, 3, 1, 2, 1, 1, 2, 3, 1, 1, 2, 1, 3, 1, 2]
        unidade = (bx1 - bx0) / (sum(larguras) + (len(larguras) - 1) * 1.2)
        x = bx0
        for w in larguras:
            barra = [(x, by0), (x + w * unidade, by0), (x + w * unidade, by1), (x, by1)]
            dc.polygon(girar(barra, angulo, (cx, cy)), fill=AZUL + (255,))
            x += (w + 1.2) * unidade
        # linha de leitura (vermelha) atravessando
        lx0, lx1 = x0 + ponta * 0.9, x1 + larg * 0.04
        linha = [(lx0, cy - alt * 0.035), (lx1, cy - alt * 0.035), (lx1, cy + alt * 0.035), (lx0, cy + alt * 0.035)]
        brilho = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        ImageDraw.Draw(brilho).polygon(girar(linha, angulo, (cx, cy)), fill=VERMELHO + (255,))
        camada = Image.alpha_composite(camada, brilho.filter(ImageFilter.GaussianBlur(n * 0.012)))
        ImageDraw.Draw(camada).polygon(girar(linha, angulo, (cx, cy)), fill=VERMELHO + (255,))

    sombra = camada.split()[3].point(lambda a: int(a * 0.28)).filter(ImageFilter.GaussianBlur(n * 0.02))
    sombra_img = Image.new("RGBA", (n, n), (0, 30, 60, 0))
    sombra_img.putalpha(sombra)
    img = Image.alpha_composite(img, sombra_img.transform((n, n), Image.AFFINE, (1, 0, -n * 0.012, 0, 1, -n * 0.02)))
    img = Image.alpha_composite(img, camada)
    return img.resize((tamanho, tamanho), Image.LANCZOS)


def com_bolinha(img: Image.Image, cor) -> Image.Image:
    img = img.copy()
    n = img.width
    d = ImageDraw.Draw(img)
    r = n * 0.18
    cx, cy = n - r - 3, n - r - 3
    d.ellipse([cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2], fill=BRANCO + (255,))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=cor + (255,))
    return img


def main():
    SAIDA.mkdir(exist_ok=True)
    grande = desenhar(512)
    grande.save(SAIDA / "logo.png")
    desenhar(64).save(SAIDA / "logo-64.png")
    tamanhos = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    imagens = [desenhar(t, detalhe=t > 24) for t in tamanhos]
    imagens[-1].save(SAIDA / "icone.ico", sizes=[(t, t) for t in tamanhos], append_images=imagens[:-1])
    bandeja = desenhar(64)
    com_bolinha(bandeja, VERDE).save(SAIDA / "bandeja-ok.png")
    com_bolinha(bandeja, VERMELHO).save(SAIDA / "bandeja-erro.png")

    # Inno Setup (tela moderna): faixa lateral 164x314 e miniatura 55x55, fundo sólido (BMP sem transparência)
    lateral = Image.new("RGB", (164, 314), AZUL)
    d = ImageDraw.Draw(lateral)
    for y in range(314):
        t = y / 314
        d.line([(0, y), (164, y)], fill=tuple(int(AZUL[i] + (AZUL_ESCURO[i] - AZUL[i]) * t) for i in range(3)))
    marca = desenhar(112)
    lateral.paste(marca, (26, 70), marca)
    lateral.save(SAIDA / "instalador-grande.bmp")
    pequeno = Image.new("RGB", (55, 55), BRANCO)
    marca_p = desenhar(55)
    pequeno.paste(marca_p, (0, 0), marca_p)
    pequeno.save(SAIDA / "instalador-pequeno.bmp")
    print("Logo e ícones em", SAIDA)


if __name__ == "__main__":
    main()
