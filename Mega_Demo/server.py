import os
from datetime import datetime

import cloudinary
import cloudinary.uploader
import cloudinary.api
from dotenv import load_dotenv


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