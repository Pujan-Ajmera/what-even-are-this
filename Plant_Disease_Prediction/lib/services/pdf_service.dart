import 'dart:io';
import 'package:flutter/services.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import '../models/analysis_result.dart';
import '../l10n/app_strings.dart';

class PdfService {
  static const String websiteUrl = 'https://urbanfarm.baraiyavishalbhai32.workers.dev';

  /// Generate and share/download the PDF report (Strictly 1 Page Maximum)
  static Future<void> downloadAndShareReport({
    required AnalysisResult result,
    required AppStrings strings,
    File? imageFile,
  }) async {
    final pdf = pw.Document();

    Uint8List? imageBytes;
    if (imageFile != null && await imageFile.exists()) {
      try {
        imageBytes = await imageFile.readAsBytes();
      } catch (_) {}
    }

    final now = DateTime.now();
    final formattedDate =
        '${now.day.toString().padLeft(2, '0')}/${now.month.toString().padLeft(2, '0')}/${now.year} ${now.hour.toString().padLeft(2, '0')}:${now.minute.toString().padLeft(2, '0')}';

    // 3-Color PDF Palette (Neutral White/Gray, Slate Dark, Forest Green)
    final greenPrimary = PdfColor.fromHex('#166534');
    final darkSlate = PdfColor.fromHex('#0F172A');
    final mediumSlate = PdfColor.fromHex('#475569');
    final borderColor = PdfColor.fromHex('#E2E8F0');
    final cardBgColor = PdfColor.fromHex('#F8FAFC');

    // Single-page PDF layout
    pdf.addPage(
      pw.Page(
        pageFormat: PdfPageFormat.a4,
        margin: const pw.EdgeInsets.symmetric(horizontal: 24, vertical: 20),
        build: (pw.Context context) {
          return pw.Column(
            crossAxisAlignment: pw.CrossAxisAlignment.stretch,
            children: [
              // 1. Header Bar
              pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                crossAxisAlignment: pw.CrossAxisAlignment.end,
                children: [
                  pw.Column(
                    crossAxisAlignment: pw.CrossAxisAlignment.start,
                    children: [
                      pw.Text(
                        'Vaidha',
                        style: pw.TextStyle(
                          fontSize: 22,
                          fontWeight: pw.FontWeight.bold,
                          color: greenPrimary,
                        ),
                      ),
                      pw.Text(
                        'Your Plant\'s AI Doctor',
                        style: pw.TextStyle(
                          fontSize: 10,
                          fontWeight: pw.FontWeight.bold,
                          color: mediumSlate,
                        ),
                      ),
                    ],
                  ),
                  pw.Column(
                    crossAxisAlignment: pw.CrossAxisAlignment.end,
                    children: [
                      pw.Container(
                        padding: const pw.EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                        decoration: pw.BoxDecoration(
                          color: cardBgColor,
                          borderRadius: pw.BorderRadius.circular(4),
                          border: pw.Border.all(color: borderColor),
                        ),
                        child: pw.Text(
                          'PLANT HEALTH REPORT',
                          style: pw.TextStyle(
                            fontSize: 8.5,
                            fontWeight: pw.FontWeight.bold,
                            color: greenPrimary,
                          ),
                        ),
                      ),
                      pw.SizedBox(height: 2),
                      pw.Text(
                        'Date: $formattedDate',
                        style: pw.TextStyle(fontSize: 8, color: mediumSlate),
                      ),
                    ],
                  ),
                ],
              ),
              pw.SizedBox(height: 8),
              pw.Divider(color: borderColor, thickness: 1),
              pw.SizedBox(height: 8),

              // 2. Diagnosis Hero Card
              pw.Container(
                padding: const pw.EdgeInsets.all(10),
                decoration: pw.BoxDecoration(
                  color: cardBgColor,
                  borderRadius: pw.BorderRadius.circular(8),
                  border: pw.Border.all(color: borderColor),
                ),
                child: pw.Row(
                  crossAxisAlignment: pw.CrossAxisAlignment.center,
                  children: [
                    if (imageBytes != null) ...[
                      pw.ClipRRect(
                        horizontalRadius: 6,
                        verticalRadius: 6,
                        child: pw.Image(
                          pw.MemoryImage(imageBytes),
                          width: 54,
                          height: 54,
                          fit: pw.BoxFit.cover,
                        ),
                      ),
                      pw.SizedBox(width: 12),
                    ],
                    pw.Expanded(
                      child: pw.Column(
                        crossAxisAlignment: pw.CrossAxisAlignment.start,
                        children: [
                          pw.Text(
                            result.conditionName.isNotEmpty
                                ? result.conditionName
                                : (result.isHealthy ? 'Healthy Plant' : 'Condition Detected'),
                            style: pw.TextStyle(
                              fontSize: 14,
                              fontWeight: pw.FontWeight.bold,
                              color: darkSlate,
                            ),
                          ),
                          pw.SizedBox(height: 2),
                          if (result.plantName.isNotEmpty)
                            pw.Text(
                              'Plant: ${result.plantName} ${result.scientificName.isNotEmpty ? "(${result.scientificName})" : ""}',
                              style: pw.TextStyle(
                                fontSize: 9.5,
                                color: mediumSlate,
                              ),
                            ),
                        ],
                      ),
                    ),
                    pw.Column(
                      crossAxisAlignment: pw.CrossAxisAlignment.end,
                      children: [
                        pw.Container(
                          padding: const pw.EdgeInsets.symmetric(horizontal: 7, vertical: 3),
                          decoration: pw.BoxDecoration(
                            color: cardBgColor,
                            borderRadius: pw.BorderRadius.circular(4),
                            border: pw.Border.all(
                              color: result.isHealthy ? greenPrimary : mediumSlate,
                            ),
                          ),
                          child: pw.Text(
                            result.isHealthy ? 'HEALTHY' : 'ISSUE DETECTED',
                            style: pw.TextStyle(
                              fontSize: 8,
                              fontWeight: pw.FontWeight.bold,
                              color: result.isHealthy ? greenPrimary : darkSlate,
                            ),
                          ),
                        ),
                        pw.SizedBox(height: 4),
                        pw.Container(
                          padding: const pw.EdgeInsets.symmetric(horizontal: 7, vertical: 3),
                          decoration: pw.BoxDecoration(
                            color: cardBgColor,
                            borderRadius: pw.BorderRadius.circular(4),
                            border: pw.Border.all(color: borderColor),
                          ),
                          child: pw.Text(
                            'CONFIDENCE: ${result.confidence.toUpperCase()}',
                            style: pw.TextStyle(
                              fontSize: 8,
                              fontWeight: pw.FontWeight.bold,
                              color: mediumSlate,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              pw.SizedBox(height: 10),

              // 3. Main 2-Column Compact Grid (Designed specifically to fit on 1 page)
              pw.Expanded(
                child: pw.Row(
                  crossAxisAlignment: pw.CrossAxisAlignment.start,
                  children: [
                    // LEFT COLUMN
                    pw.Expanded(
                      child: pw.Column(
                        crossAxisAlignment: pw.CrossAxisAlignment.start,
                        children: [
                          // Description & Overview
                          if (result.description.isNotEmpty) ...[
                            _buildPdfSectionHeader('Overview & Description', greenPrimary),
                            pw.Text(
                              result.description,
                              maxLines: 4,
                              style: pw.TextStyle(fontSize: 8.5, color: darkSlate, lineSpacing: 1.3),
                            ),
                            pw.SizedBox(height: 10),
                          ],

                          // Symptoms
                          if (result.symptoms.isNotEmpty) ...[
                            _buildPdfSectionHeader('Observed Symptoms', greenPrimary),
                            _buildPdfBulletList(result.symptoms.take(3).toList(), darkSlate),
                            pw.SizedBox(height: 10),
                          ],

                          // Causes
                          if (result.causes.isNotEmpty) ...[
                            _buildPdfSectionHeader('Underlying Causes', greenPrimary),
                            _buildPdfBulletList(result.causes.take(3).toList(), darkSlate),
                            pw.SizedBox(height: 10),
                          ],

                          // Prevention Tips
                          if (result.preventionTips.isNotEmpty) ...[
                            _buildPdfSectionHeader('Prevention & Care', greenPrimary),
                            _buildPdfBulletList(result.preventionTips.take(3).toList(), darkSlate),
                            pw.SizedBox(height: 10),
                          ],
                        ],
                      ),
                    ),

                    pw.SizedBox(width: 16),

                    // RIGHT COLUMN
                    pw.Expanded(
                      child: pw.Column(
                        crossAxisAlignment: pw.CrossAxisAlignment.start,
                        children: [
                          // Step-by-Step Treatment
                          if (result.treatmentSteps.isNotEmpty) ...[
                            _buildPdfSectionHeader('Step-by-Step Treatment Plan', greenPrimary),
                            _buildPdfNumberedList(result.treatmentSteps.take(3).toList(), darkSlate),
                            pw.SizedBox(height: 10),
                          ],

                          // Desi / Home Remedies
                          if (result.desiSolutions.isNotEmpty) ...[
                            _buildPdfSectionHeader('Desi / Home Remedies (Organic)', greenPrimary),
                            pw.Container(
                              padding: const pw.EdgeInsets.all(6),
                              decoration: pw.BoxDecoration(
                                color: cardBgColor,
                                borderRadius: pw.BorderRadius.circular(6),
                                border: pw.Border.all(color: borderColor),
                              ),
                              child: _buildPdfBulletList(result.desiSolutions.take(2).toList(), darkSlate),
                            ),
                            pw.SizedBox(height: 10),
                          ],

                          // Chemical / Medical Solutions
                          if (result.medicalSolutions.isNotEmpty) ...[
                            _buildPdfSectionHeader('Medical / Active Ingredients', greenPrimary),
                            pw.Container(
                              padding: const pw.EdgeInsets.all(6),
                              decoration: pw.BoxDecoration(
                                color: cardBgColor,
                                borderRadius: pw.BorderRadius.circular(6),
                                border: pw.Border.all(color: borderColor),
                              ),
                              child: _buildPdfBulletList(result.medicalSolutions.take(2).toList(), darkSlate),
                            ),
                            pw.SizedBox(height: 10),
                          ],

                          // Expert Help or Unsure Note
                          if (result.whenToSeekExpertHelp.isNotEmpty || result.noteIfUnsure.isNotEmpty) ...[
                            _buildPdfSectionHeader('Agronomic Advisory', greenPrimary),
                            pw.Text(
                              result.whenToSeekExpertHelp.isNotEmpty
                                  ? result.whenToSeekExpertHelp
                                  : result.noteIfUnsure,
                              maxLines: 3,
                              style: pw.TextStyle(fontSize: 8, color: mediumSlate, lineSpacing: 1.2),
                            ),
                          ],
                        ],
                      ),
                    ),
                  ],
                ),
              ),

              // 4. Footer Bar
              pw.SizedBox(height: 6),
              pw.Divider(color: borderColor, thickness: 1),
              pw.SizedBox(height: 4),
              pw.Row(
                mainAxisAlignment: pw.MainAxisAlignment.spaceBetween,
                children: [
                  pw.Text(
                    'Disclaimer: AI suggestions are for informational guidance. Consult local experts before spraying.',
                    style: pw.TextStyle(fontSize: 7, color: mediumSlate),
                  ),
                  pw.Text(
                    'Smart Farming Portal: $websiteUrl',
                    style: pw.TextStyle(fontSize: 7, color: greenPrimary),
                  ),
                ],
              ),
            ],
          );
        },
      ),
    );

    final cleanCondition = result.conditionName.replaceAll(RegExp(r'[^a-zA-Z0-9]'), '_');
    final filename = 'Vaidha_Report_${cleanCondition.isEmpty ? "Diagnosis" : cleanCondition}.pdf';

    await Printing.sharePdf(
      bytes: await pdf.save(),
      filename: filename,
    );
  }

  static pw.Widget _buildPdfSectionHeader(String title, PdfColor color) {
    return pw.Padding(
      padding: const pw.EdgeInsets.only(bottom: 4),
      child: pw.Text(
        title,
        style: pw.TextStyle(
          fontSize: 9.5,
          fontWeight: pw.FontWeight.bold,
          color: color,
        ),
      ),
    );
  }

  static pw.Widget _buildPdfBulletList(List<String> items, PdfColor textColor) {
    return pw.Column(
      crossAxisAlignment: pw.CrossAxisAlignment.start,
      children: items.map((item) {
        return pw.Padding(
          padding: const pw.EdgeInsets.only(bottom: 2.5),
          child: pw.Row(
            crossAxisAlignment: pw.CrossAxisAlignment.start,
            children: [
              pw.Text('• ', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 8.5, color: textColor)),
              pw.Expanded(
                child: pw.Text(
                  item,
                  style: pw.TextStyle(fontSize: 8.5, color: textColor, lineSpacing: 1.2),
                  maxLines: 2,
                ),
              ),
            ],
          ),
        );
      }).toList(),
    );
  }

  static pw.Widget _buildPdfNumberedList(List<String> items, PdfColor textColor) {
    return pw.Column(
      crossAxisAlignment: pw.CrossAxisAlignment.start,
      children: items.asMap().entries.map((entry) {
        final idx = entry.key + 1;
        final item = entry.value;
        return pw.Padding(
          padding: const pw.EdgeInsets.only(bottom: 2.5),
          child: pw.Row(
            crossAxisAlignment: pw.CrossAxisAlignment.start,
            children: [
              pw.Text('$idx. ', style: pw.TextStyle(fontWeight: pw.FontWeight.bold, fontSize: 8.5, color: textColor)),
              pw.Expanded(
                child: pw.Text(
                  item,
                  style: pw.TextStyle(fontSize: 8.5, color: textColor, lineSpacing: 1.2),
                  maxLines: 2,
                ),
              ),
            ],
          ),
        );
      }).toList(),
    );
  }
}
