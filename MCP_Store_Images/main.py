from fastmcp import FastMCP
import os
from datetime import datetime,timezone
from fastmcp.utilities.types import Image
import cloudinary
import cloudinary.uploader
import requests
import cloudinary.api
from dotenv import load_dotenv
mcp = FastMCP("Images")

load_dotenv()

class CloudinaryService:
    def __init__(self):
        cloud_name = os.getenv("CLOUDINARY_CLOUD_NAME")
        api_key = os.getenv("CLOUDINARY_API_KEY")
        api_secret = os.getenv("CLOUDINARY_API_SECRET")

        if not cloud_name:
            raise ValueError("CLOUDINARY_CLOUD_NAME is missing")

        if not api_key:
            raise ValueError("CLOUDINARY_API_KEY is missing")

        if not api_secret:
            raise ValueError("CLOUDINARY_API_SECRET is missing")

        cloudinary.config(
            cloud_name=cloud_name,
            api_key=api_key,
            api_secret=api_secret,
            secure=True
        )

        self.cloudinary = cloudinary
        self.uploader = cloudinary.uploader
        self.api = cloudinary.api

    def upload_image(self, image_path, folder="images"):
        """
        Upload an image to Cloudinary.

        Returns:
            Cloudinary upload response dictionary.
        """

        result = self.uploader.upload(
            image_path,
            folder=folder,
            resource_type="image"
        )

        return result

    def delete_image(self, public_id):
        """
        Delete an image using its public_id.
        """

        return self.uploader.destroy(
            public_id,
            resource_type="image"
        )

    def get_image(self, public_id):
        """
        Get information about an image.
        """

        return self.api.resource(
            public_id,
            resource_type="image"
        )

    def get_images(self, folder="images", max_results=100):
        """
        Get images stored inside a folder.
        """

        result = self.api.resources(
            type="upload",
            resource_type="image",
            prefix=folder,
            max_results=max_results
        )

        return result.get("resources", [])

    def get_today_images(self):
        """
        Get images uploaded today.
        """

        result = self.api.resources(
            type="upload",
            resource_type="image",
            max_results=100
        )

        today = datetime.now(timezone.utc).date()
        today_images = []

        for image in result.get("resources", []):
            created_at = datetime.fromisoformat(
                image["created_at"].replace("Z", "+00:00")
            )

            if created_at.date() == today:
                today_images.append(image)

        return today_images

    from datetime import datetime, timezone


def delete_images_before(self, date):
    """
    Delete all images created before the given date.

    date format:
        YYYY-MM-DD
    """

    cutoff_date = datetime.strptime(
        date, "%Y-%m-%d"
    ).date()

    deleted = []

    result = self.cloudinary.api.resources(
        type="upload",
        resource_type="image",
        max_results=100
    )

    for image in result.get("resources", []):

        created_at = datetime.fromisoformat(
            image["created_at"].replace("Z", "+00:00")
        )

        if created_at.date() < cutoff_date:

            public_id = image["public_id"]

            delete_result = self.cloudinary.uploader.destroy(
                public_id,
                resource_type="image"
            )

            if delete_result.get("result") == "ok":
                deleted.append(public_id)

    return deleted


service = CloudinaryService()

@mcp.tool
def upload_image(image_path: str, folder: str = "images"):
    """
    Upload an image to Cloudinary.

    Args:
        image_path (str): Path to the image file.
        folder (str): Folder in Cloudinary to upload the image to.

    Returns:
        dict: Cloudinary upload response.
    """
    return service.upload_image(image_path, folder)


@mcp.tool
def delete_image(public_id: str):
    """
    Delete an image from Cloudinary using its public_id.

    Args:
        public_id (str): The public_id of the image to delete.

    Returns:
        dict: Cloudinary delete response.

    """
    return service.delete_image(public_id)


@mcp.tool
def get_image(public_id: str):
    """
    Get information about an image from Cloudinary using its public_id.

    Args:
        public_id (str): The public_id of the image to retrieve.

    Returns:
        dict: Cloudinary get response.

    """
    return service.get_image(public_id)

@mcp.tool
def get_images(folder: str = "images", max_results: int = 100):
    """
    Get images stored inside a folder in Cloudinary.

    Args:
        folder (str): The folder in Cloudinary to retrieve images from.
        max_results (int): Maximum number of results to retrieve.

    Returns:
        list: List of images in the specified folder.
    """
    return service.get_images(folder, max_results)


@mcp.tool

@mcp.tool()
def get_today_images() -> list[Image]:
    """
    Get images uploaded today in Cloudinary.
    
    """

    images = service.get_today_images()

    result = []

    for image in images:
        response = requests.get(
            image["secure_url"],
            timeout=30
        )
        response.raise_for_status()

        content_type = response.headers.get("Content-Type", "")

        if content_type == "image/jpeg":
            image_format = "jpeg"
        elif content_type == "image/png":
            image_format = "png"
        elif content_type == "image/webp":
            image_format = "webp"
        elif content_type == "image/gif":
            image_format = "gif"
        else:
            raise ValueError(
                f"Unsupported image format: {content_type}"
            )

        result.append(
            Image(
                data=response.content,
                format=image_format
            )
        )
    return result

@mcp.tool
def delete_images_before(date: str):
    """
    Delete all images created before the given date in Cloudinary.

    Args:
        date (str): The cutoff date in YYYY-MM-DD format.

    Returns:
        list: List of public_ids of deleted images.
    """
    return service.delete_images_before(date)


if __name__ == "__main__":
    mcp.run()