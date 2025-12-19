# Requirements Document

## Introduction

本功能旨在增强NodeSeek Bot的AI总结能力，确保帖子中图片的内容能够被正确识别并包含在最终的总结中。当前系统已有图片总结的基础架构，但存在图片内容未能有效整合到总结中的问题。本需求将改进图片内容识别的可靠性、调试能力和用户体验。

## Glossary

- **Image_Summary_System**: 负责下载帖子图片、调用视觉AI模型识别图片内容、并将识别结果整合到最终总结中的子系统
- **Vision_Model**: 支持图片输入的AI模型（如GPT-4V、Claude 3 Vision等），能够分析图片内容并生成文字描述
- **Data_URL**: Base64编码的图片数据URL格式，用于将图片内容传递给AI模型
- **Image_Extraction**: 从HTML或Markdown内容中提取图片URL的过程
- **Fulltext_Fetch**: 从原帖页面抓取完整内容（包括图片）的过程

## Requirements

### Requirement 1

**User Story:** As a user, I want the AI summary to include information from images in posts, so that I can understand the complete content without opening the original post.

#### Acceptance Criteria

1. WHEN a post contains images with text or data THEN the Image_Summary_System SHALL extract and include that information in the summary
2. WHEN the Vision_Model successfully identifies image content THEN the Image_Summary_System SHALL display the results in a dedicated "图片识别" section
3. WHEN image content contains specific data (prices, speeds, configurations) THEN the Image_Summary_System SHALL preserve those exact values in the summary
4. WHEN multiple images exist in a post THEN the Image_Summary_System SHALL process up to 10 images and summarize each one

### Requirement 2

**User Story:** As a developer, I want to diagnose why image summaries are missing, so that I can fix issues and improve the system reliability.

#### Acceptance Criteria

1. WHEN image download fails THEN the Image_Summary_System SHALL log the failure reason with the image URL
2. WHEN the Vision_Model API call fails THEN the Image_Summary_System SHALL log the error details including model name and error message
3. WHEN no images are found in a post THEN the Image_Summary_System SHALL log that no images were detected
4. WHEN image processing completes THEN the Image_Summary_System SHALL log the count of successfully processed images

### Requirement 3

**User Story:** As a system administrator, I want to verify that the Vision_Model is properly configured, so that image recognition works correctly.

#### Acceptance Criteria

1. WHEN the configured AI model does not support vision THEN the Image_Summary_System SHALL log a warning indicating vision capability is required
2. WHEN the AI_API_KEY or AI_BASE_URL is not configured THEN the Image_Summary_System SHALL skip image summarization and log the reason
3. WHEN image summarization is disabled via configuration THEN the Image_Summary_System SHALL not attempt to process images

### Requirement 4

**User Story:** As a user, I want image content to be integrated with the text summary, so that I get a coherent understanding of the post.

#### Acceptance Criteria

1. WHEN both text and image summaries are available THEN the Image_Summary_System SHALL combine them into a unified summary context
2. WHEN image content provides key information not in the text THEN the Image_Summary_System SHALL ensure that information appears in key_points
3. WHEN the text summary and image summary contain related information THEN the Image_Summary_System SHALL avoid redundant duplication

### Requirement 5

**User Story:** As a developer, I want to test image extraction from various HTML structures, so that I can ensure broad compatibility.

#### Acceptance Criteria

1. WHEN HTML contains standard img tags THEN the Image_Extraction SHALL extract the src attribute
2. WHEN HTML contains lazy-loaded images with data-src THEN the Image_Extraction SHALL extract the data-src attribute
3. WHEN HTML contains srcset attributes THEN the Image_Extraction SHALL extract all image URLs from srcset
4. WHEN Markdown contains image syntax THEN the Image_Extraction SHALL extract the image URL
5. WHEN image URLs are relative THEN the Image_Extraction SHALL resolve them to absolute URLs using the post base URL
