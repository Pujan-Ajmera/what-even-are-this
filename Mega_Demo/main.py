from server import CloudinaryService

cloud = CloudinaryService()

images = cloud.get_today_images()
print(images)