// Render the utterance with the host's Unicode font. The native simulator
// font drops ṣ and some combining tone marks. Send packed Gray4 tiles.
const width = 192, height = 96;
export const tiles = [0,1,2].map(i => ({
  containerID: i + 3, containerName:'words'+i,
  xPosition: i*width, yPosition:78, width, height
}));
export function rasterize(text) {
  const canvas = document.createElement('canvas');
  canvas.width = width*3;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = 'black';
  ctx.fillRect(0,0,canvas.width,height);
  let lines;
  for (const size of [27,24,21,18]) {
    ctx.font = size+'px sans-serif';
    lines = [''];
    for (const word of text.split(/\s+/)) {
      if (ctx.measureText(word).width > canvas.width-24) return null;
      const next = [lines.at(-1), word].filter(Boolean).join(' ');
      if (ctx.measureText(next).width > canvas.width-24) lines.push(word);
      else lines[lines.length-1] = next;
    }
    const step = size+6;
    if (lines.length*step > height) continue;
    ctx.fillStyle = 'white';
    lines.forEach((line,i) => ctx.fillText(line,12,size+i*step));
    return tiles.map((tile,i) => {
      const rgba = ctx.getImageData(i*width,0,width,height).data;
      const bytes = new Uint8Array(width*height/2);
      for(let j=0;j<bytes.length;j++) bytes[j]=(rgba[j*8]&240) | (rgba[j*8+4]>>4);
      return bytes;
    });
  }
  return null;
}
