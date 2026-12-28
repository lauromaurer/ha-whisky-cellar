// The surface of a bottle made from its product picture. The skin file (see backend/app/cutout.py) holds the picture,
// a mask of what stays when the whisky is gone (labels, cap), and the plain colour of the glass at each height.
import { BackSide, Color, FrontSide, ShaderMaterial, UniformsLib, UniformsUtils, type Texture } from "three";
import type { BottleLook } from "./api";

/** Width of the strip with the plain colours, in pixels of the skin file. */
export const PLAIN_STRIP = 16;

/** `inside` = the far wall, seen through the empty part. */
export function skinMaterial(look: BottleLook, skin: Texture, inside: boolean): ShaderMaterial {
  const { width } = skin.image as { width: number };
  const material = new ShaderMaterial({
    uniforms: UniformsUtils.merge([
      UniformsLib.fog,
      {
        reach: { value: Math.max(...look.model!.outline) },
        picture: { value: (width - PLAIN_STRIP) / 2 / width },
        level: { value: 1 },
        lean: { value: 0 },
        fill: { value: look.model!.fill },
        cap: { value: look.model!.cap },
        liquid: { value: new Color(look.liquid) },
        clear: { value: look.glass === "clear" ? 1 : 0 },
        inside: { value: inside ? 1 : 0 },
      },
    ]),
    fog: true,
    transparent: true,
    depthWrite: false,
    side: inside ? BackSide : FrontSide,
    vertexShader: `
      varying vec3 vAt; varying vec3 vNormalView; varying vec3 vToEye; varying vec2 vAround;
      #include <fog_pars_vertex>
      void main() {
        vec4 mvPosition = modelViewMatrix * vec4(position, 1.0);
        vAt = position; vAround = normal.xz;
        vNormalView = normalMatrix * normal; vToEye = -mvPosition.xyz;
        gl_Position = projectionMatrix * mvPosition;
        #include <fog_vertex>
      }`,
    fragmentShader: `
      uniform sampler2D skin; uniform float reach; uniform float picture; uniform float level; uniform float lean;
      uniform float fill; uniform float cap; uniform vec3 liquid; uniform float clear; uniform float inside;
      varying vec3 vAt; varying vec3 vNormalView; varying vec3 vToEye; varying vec2 vAround;
      #include <fog_pars_fragment>
      float bright(vec3 c) { return dot(c, vec3(0.3, 0.59, 0.11)); }
      void main() {
        float facing = abs(dot(normalize(vNormalView), normalize(vToEye)));
        // 0 = front, 1 = side, 2 = back.
        float around = 1.0 - normalize(vAround).y;
        // The picture was taken straight from the front, so it is laid on by width.
        float across = clamp(vAt.x / reach, -1.0, 1.0) * 0.982;
        float x = (0.5 + 0.5 * across) * picture;
        vec3 photo = texture2D(skin, vec2(x, vAt.y)).rgb;
        float keep = texture2D(skin, vec2(picture + x, vAt.y)).r;
        vec3 plain = texture2D(skin, vec2(1.0 - 0.5 * (1.0 - 2.0 * picture), vAt.y)).rgb;
        // The back of the bottle: no picture of it, so its plain colours with darker flanks.
        plain *= 0.3 + 0.8 * smoothstep(0.05, 0.95, facing) + 0.25 * exp(-max(0.0, vAt.y - 0.04) * 14.0);
        float turn = mix(smoothstep(0.62, 1.1, around), step(1.2, around), smoothstep(0.4, 0.6, keep) * step(vAt.y, fill));
        vec3 colour = mix(photo, plain, turn);
        keep *= 1.0 - step(0.5, turn);
        keep = max(keep, step(0.5, turn) * step(cap, vAt.y));

        float surface = level + lean * vAt.x;
        float empty = smoothstep(-0.0008, 0.0008, vAt.y - surface) * (1.0 - smoothstep(0.35, 0.65, keep));
        // Taking the whisky out: what is darker than it are shadows in the glass, what is whiter are reflections.
        float was = vAt.y < fill ? bright(liquid) : 0.92;
        float shade = clamp(bright(colour) / was, 0.0, 1.0);
        float shine = smoothstep(0.35, 0.95, min(colour.r, min(colour.g, colour.b))) * step(vAt.y, fill);
        float edge = pow(1.0 - facing, 2.5);
        vec3 glass = mix(vec3(0.16, 0.18, 0.17), vec3(0.95, 0.97, 0.96), max(shine, 0.55 * shade));
        float veil = clamp(0.07 + 0.5 * (1.0 - shade) + 0.85 * shine + 0.4 * edge, 0.0, 0.92);
        vec3 tinted = mix(colour, colour * 0.6 + 0.12, 0.5);
        glass = mix(tinted, glass, clear);
        veil = mix(0.82, veil, clear);

        float alpha = mix(1.0, veil, empty);
        colour = mix(colour, glass, empty);
        if (inside > 0.5) {
          // The far wall: the reverse of the labels, and nothing where the whisky hides it.
          if (vAt.y < surface) discard;
          alpha = mix(0.3, 0.12 + 0.3 * edge, empty);
          colour = mix(vec3(0.62, 0.58, 0.52), glass, empty);
        }
        gl_FragColor = vec4(colour, alpha);
        // The picture is shown as it is: no light and no tone mapping on top.
        #include <colorspace_fragment>
        #include <fog_fragment>
      }`,
  });
  material.uniforms.skin = { value: skin };
  return material;
}
