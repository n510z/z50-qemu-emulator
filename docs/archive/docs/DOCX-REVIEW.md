# What two documents give the Z50 emulator

[Русская версия](DOCX-REVIEW.ru.md)

> Archival document. Original: working folder %USERPROFILE%\Desktop\emulator (no date stated in the text).

"Connecting camera sensors to a PC" and "The Architecture of Video and Firmware of Nikon" were read. The originals were saved by the user into Downloads; they were not modified. The text, the link lists, the SHA-256 and the review of the embedded formulas are in `docs/source-extracts`. Some of the numbers in Word are stored as images: the text extraction alone is incomplete. The formulas were reviewed separately. These documents are research materials, not commands to modify the camera.

## Useful conclusions

The sensor control, the frame formation, DMA, image processing and encoding must be modelled separately. The CPU executes the firmware and configures the peripherals; a single execution of ARM code does not replace the pixel processing by the hardware blocks. For our stand what matters are the registers, memory and interrupts visible to the firmware. Electrical reproduction of every line of the physical interface is not required for that.

Open gate means the preservation of the image area. It is not necessarily reading every photodiode and not necessarily a square pixel in the file. Changing `pasp` changes the displayed proportions but does not by itself return the discarded lines. The sensor window, every subsequent crop and the real picture in the recorded file must be verified.

The exposure time, the line readout time and the frame period are different quantities. The formula `number of lines × line period` estimates the time of a sequential readout; a conclusion about an allowed frame rate also requires the service intervals, the ADC mode, the buffers and the possibility of overlapping operations. Substituting the line period measured for the Z6 into the Z50 is inadmissible.

## What must not be accepted as a Z50 specification

| Statement of the materials | Assessment for the project |
|---|---|
| The Z50 uses an IMX321 and eight Sub-LVDS lines | Not confirmed by the available SPI dumps, by the marking of our particular sensor, or by the documentation of its variant. The second document generalizes SLVS-EC to EXPEED 6; this is an internal contradiction of the materials |
| Line period 6.53/12.65 µs, generator 72 MHz | Given for the Z6/IMX410. They do not become parameters of the Z50 model |
| EXPEED 6 contains an accessible H.265 | The stock Z50 specification states H.264. The presence and accessibility of HEVC in the particular chip/firmware are not established |
| Any Full HD coder has an immutable height limit of 1088 | Macroblock alignment explains 1088 in some streams but does not prove a hardware limit of all coders. The SigmaStar/AMD data do not describe EXPEED registers |
| It is enough to change the scaler window for open gate | Our S71–S76 show a dependence on stride, memory, filters, IMP tiles and the recording stop. Changing one window is not enough |
| Linux/libcamera and an FPGA bridge run the Z50 | This is a different camera architecture. Linux drivers do not replace the T-Kernel, the queues and the peripherals expected by the stock EG module |
| Removing a software limit guarantees the mode works | It does not check the throughput, the thermal regime, the absence of dropped frames or the MOV finalization |

The official [Nikon Z50 specification](https://imaging.nikon.com/imaging/lineup/mirrorless/z_50/) confirms photo 5568×3712, the stock 4K 24/25/30p and H.264. These are the available product modes, not a list of all hidden capabilities of the silicon. The 24p frequency is in fact 23.976 frames/s.

[The Sony SLVS-EC description](https://www.sony-semicon.com/en/technology/is/slvsec.html) confirms the embedded synchronization and the absence of a separate clock line in this interface. It does not determine which interface is installed in the Z50.

## Application to the current code

The sensor already has a model of the SPI packets and of the window; the RAW-DMA and the horizontal-vertical resizer process synthetic pixels. This is verified by transferring the buffer contents, not only by a ready flag. Real noise, exposure, analog gain, electrical timings and the physical sensor link are not yet reproduced.

v10 added the IMP registers and the execution of the stock functions of its configuration. The automatic declaration of the IMP as complete is disabled: the separate experimental bridge is not a model of debayerization/colour. H.264 does not produce a bitstream. Therefore the absence of full video cannot currently be explained by one "non-working sensor block": the natural start of the capture tasks, the IMP, the coder and the file chain still remain.

The next source of accuracy is synchronized measurements of the Z50 itself: the state before the start, a working frame, the first error IRQ, the stop. The already read mode and calibration tables need to be linked with the native selectors and request IDs. A post-failure RAM dump must not be loaded wholesale into the emulator and the resulting readiness counted as a normal camera start.
